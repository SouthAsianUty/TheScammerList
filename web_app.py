import os
import hmac
import time
import uuid
import json
import secrets
import logging
from datetime import timedelta
from functools import wraps
from typing import List, Dict
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    abort,
)
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix
from dotenv import load_dotenv
import database as db
import urllib.request
import urllib.parse

load_dotenv()

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.permanent_session_lifetime = timedelta(hours=2)

# Secure session cookie settings
IS_PRODUCTION = bool(os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RENDER"))
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = IS_PRODUCTION

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # 32MB max upload

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [int(i.strip()) for i in os.getenv("ADMIN_IDS", "").split(",") if i.strip().isdigit()]
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin").strip()
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "").strip()

# Brute-force protection: track failed login attempts per IP
FAILED_LOGINS: Dict[str, List[float]] = {}
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_WINDOW_SECONDS = 15 * 60

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"


def is_ip_locked(ip: str) -> bool:
    now = time.time()
    attempts = [t for t in FAILED_LOGINS.get(ip, []) if now - t < LOCKOUT_WINDOW_SECONDS]
    FAILED_LOGINS[ip] = attempts
    return len(attempts) >= MAX_LOGIN_ATTEMPTS


def record_failed_login(ip: str) -> None:
    now = time.time()
    attempts = [t for t in FAILED_LOGINS.get(ip, []) if now - t < LOCKOUT_WINDOW_SECONDS]
    attempts.append(now)
    FAILED_LOGINS[ip] = attempts


def clear_failed_logins(ip: str) -> None:
    FAILED_LOGINS.pop(ip, None)


def get_csrf_token() -> str:
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_hex(32)
        session["csrf_token"] = token
    return token


def verify_csrf() -> None:
    expected = session.get("csrf_token", "")
    provided = request.form.get("csrf_token", "")
    if not expected or not provided or not hmac.compare_digest(expected, provided):
        abort(403)


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper


@app.after_request
def add_security_headers(response):
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    if request.path.startswith("/admin"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    return response


def send_telegram_admin_log(text: str) -> None:
    """Send a concise audit/sync alert to Telegram admins whenever a change happens on Web Admin"""
    if not BOT_TOKEN or not ADMIN_IDS:
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    for admin_id in ADMIN_IDS:
        try:
            payload = {"chat_id": admin_id, "text": text}
            data = urllib.parse.urlencode(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data)
            with urllib.request.urlopen(req, timeout=5):
                pass
        except Exception as e:
            logger.warning(f"Could not send admin log to {admin_id}: {e}")


def notify_telegram_admin(report_id: int):
    """Notify Telegram admin when a new report is submitted from the website"""
    if not BOT_TOKEN or not ADMIN_IDS:
        return

    rep = db.get_report_by_id(report_id)
    if not rep:
        return

    msg = (
        f"🚨 NEW WEB SCAM REPORT #{rep['id']}\n\n"
        f"👤 Target: @{rep['target']}\n"
        f"📦 Deal / Item: {rep['deal_type']}\n"
        f"💳 Payment: {rep['payment_method']}\n"
        f"💰 Amount: {rep['amount']}\n"
        f"📍 Payment Details: {rep['payment_address'] or 'N/A'}\n"
        f"📝 Description: {rep['reason']}\n\n"
        f"🖼️ Proof Images: {len(rep.get('proof_images', []))} attached\n"
        f"👤 Reporter: {rep['reporter_contact'] or 'Anonymous'}\n"
    )

    inline_keyboard = {
        "inline_keyboard": [
            [
                {"text": "✅ Approve & Blacklist", "callback_data": f"rep_app_{report_id}"},
                {"text": "❌ Reject", "callback_data": f"rep_rej_{report_id}"},
            ]
        ]
    }

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    for admin_id in ADMIN_IDS:
        try:
            payload = {
                "chat_id": admin_id,
                "text": msg,
                "reply_markup": json.dumps(inline_keyboard),
            }
            data = urllib.parse.urlencode(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data)
            with urllib.request.urlopen(req, timeout=5):
                pass
        except Exception as e:
            logger.warning(f"Could not send Telegram notification to {admin_id}: {e}")

        photo_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
        for img_name in rep.get("proof_images", [])[:3]:
            try:
                img_path = os.path.join(app.config["UPLOAD_FOLDER"], img_name)
                if os.path.exists(img_path):
                    with open(img_path, "rb") as f:
                        import httpx
                        httpx.post(
                            photo_url,
                            data={"chat_id": admin_id, "caption": f"Proof for #{rep['id']} (@{rep['target']})"},
                            files={"photo": f},
                            timeout=10,
                        )
            except Exception as e:
                logger.warning(f"Could not send proof photo to admin: {e}")


def save_uploaded_images(files) -> List[str]:
    saved_images: List[str] = []
    for file in files:
        if file and file.filename and allowed_file(file.filename):
            unique_name = f"{uuid.uuid4().hex[:12]}_{secure_filename(file.filename)}"
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
            file.save(save_path)
            saved_images.append(unique_name)
    return saved_images


@app.route("/")
def index():
    search_query = request.args.get("q", "").strip()
    payment_method = request.args.get("method", "all").strip()

    scammers = db.list_scammers(limit=100, offset=0, search=search_query, payment_method=payment_method)
    total_scammers = db.count_scammers()

    total_amount_lost = "$0"
    if total_scammers > 0:
        total_amount_lost = f"{total_scammers * 250}+ USD"

    return render_template(
        "index.html",
        scammers=scammers,
        total_scammers=total_scammers,
        total_amount_lost=total_amount_lost,
        search_query=search_query,
        current_method=payment_method,
    )


@app.route("/report", methods=["GET", "POST"])
def report():
    if request.method == "POST":
        target = request.form.get("target", "").strip()
        deal_type = request.form.get("deal_type", "").strip()
        payment_method = request.form.get("payment_method", "").strip()
        payment_address = request.form.get("payment_address", "").strip()
        amount = request.form.get("amount", "").strip()
        reason = request.form.get("reason", "").strip()
        proof_video = request.form.get("proof_video", "").strip()
        reporter_contact = request.form.get("reporter_contact", "").strip()

        if not target or not reason or not amount:
            flash("Please fill in all required fields.", "error")
            return redirect(url_for("report"))

        saved_images = save_uploaded_images(request.files.getlist("proof_images"))

        report_id = db.add_report(
            target=target,
            reason=reason,
            deal_type=deal_type,
            payment_method=payment_method,
            payment_address=payment_address,
            amount=amount,
            proof_images=saved_images,
            proof_video=proof_video,
            reported_by_id="web",
            reported_by_name="Web Visitor",
            reporter_contact=reporter_contact,
        )

        try:
            notify_telegram_admin(report_id)
        except Exception as e:
            logger.error(f"Error in notifying Telegram admin: {e}")

        return redirect(url_for("report_success", report_id=report_id))

    return render_template("report.html")


@app.route("/report/success/<int:report_id>")
def report_success(report_id: int):
    rep = db.get_report_by_id(report_id)
    if not rep:
        return redirect(url_for("index"))

    return render_template(
        "success.html",
        report_id=report_id,
        target=rep["target"],
        deal_type=rep["deal_type"],
        amount=rep["amount"],
    )


# ----------------- SECURE ADMIN ROUTES -----------------

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("is_admin"):
        return redirect(url_for("admin_panel"))

    password_configured = bool(ADMIN_PASSWORD)
    csrf_token = get_csrf_token()

    if request.method == "POST":
        verify_csrf()
        if not password_configured:
            flash("Admin login is disabled until ADMIN_PASSWORD is configured.", "error")
            return redirect(url_for("admin_login"))

        ip = get_client_ip()
        if is_ip_locked(ip):
            flash("Too many failed login attempts. Please wait 15 minutes and try again.", "error")
            return redirect(url_for("admin_login"))

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user_ok = hmac.compare_digest(username, ADMIN_USERNAME)
        pass_ok = hmac.compare_digest(password, ADMIN_PASSWORD)

        if user_ok and pass_ok:
            clear_failed_logins(ip)
            session.clear()
            session.permanent = True
            session["is_admin"] = True
            session["admin_user"] = username
            session["csrf_token"] = secrets.token_hex(32)
            send_telegram_admin_log(f"🔐 Web Admin Login: '{username}' signed in from IP {ip}.")
            flash("Signed in to Admin Control Panel.", "success")
            return redirect(url_for("admin_panel"))
        else:
            record_failed_login(ip)
            logger.warning(f"Failed admin login attempt from IP {ip}")
            flash("Invalid username or password.", "error")
            return redirect(url_for("admin_login"))

    return render_template(
        "admin_login.html",
        password_configured=password_configured,
        csrf_token=csrf_token,
    )


@app.route("/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    verify_csrf()
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin_panel():
    pending_reports = db.get_pending_reports()
    scammers = db.list_scammers(limit=200, offset=0)
    return render_template(
        "admin.html",
        pending_reports=pending_reports,
        scammers=scammers,
        admin_user=session.get("admin_user", "Admin"),
        csrf_token=get_csrf_token(),
    )


@app.route("/admin/action", methods=["POST"])
@admin_required
def admin_action():
    verify_csrf()
    report_id = int(request.form.get("report_id", 0))
    action = request.form.get("action", "")
    admin_user = session.get("admin_user", "Web Admin")

    if action == "approve":
        rep = db.resolve_report(report_id, status="approved", reviewed_by=admin_user)
        if rep:
            db.add_scammer(
                identifier=rep["target"],
                reason=rep["reason"],
                added_by=f"Web Admin ({admin_user}, Report #{report_id})",
                deal_type=rep["deal_type"],
                payment_method=rep["payment_method"],
                payment_address=rep["payment_address"],
                amount=rep["amount"],
                proof_images=rep.get("proof_images", []),
                proof_video=rep.get("proof_video", ""),
            )
            send_telegram_admin_log(
                f"✅ Web Admin Approved Report #{report_id}: @{rep['target']} is now live on Website & Bot."
            )
            flash(f"Report #{report_id} for @{rep['target']} approved & synced to Telegram bot!", "success")
    elif action == "reject":
        rep = db.resolve_report(report_id, status="rejected", reviewed_by=admin_user)
        if rep:
            send_telegram_admin_log(f"❌ Web Admin Rejected Report #{report_id} (@{rep['target']}).")
        flash(f"Report #{report_id} rejected.", "info")

    return redirect(url_for("admin_panel"))


@app.route("/admin/scammer/add", methods=["POST"])
@admin_required
def admin_add_scammer():
    verify_csrf()
    identifier = request.form.get("identifier", "").strip()
    deal_type = request.form.get("deal_type", "").strip() or "General"
    payment_method = request.form.get("payment_method", "").strip() or "Unknown"
    payment_address = request.form.get("payment_address", "").strip()
    amount = request.form.get("amount", "").strip() or "0"
    reason = request.form.get("reason", "").strip()
    proof_video = request.form.get("proof_video", "").strip()
    admin_user = session.get("admin_user", "Web Admin")

    if not identifier or not reason:
        flash("Identifier and Reason are required.", "error")
        return redirect(url_for("admin_panel"))

    saved_images = save_uploaded_images(request.files.getlist("proof_images"))

    db.add_scammer(
        identifier=identifier,
        reason=reason,
        added_by=f"Web Admin ({admin_user})",
        deal_type=deal_type,
        payment_method=payment_method,
        payment_address=payment_address,
        amount=amount,
        proof_images=saved_images,
        proof_video=proof_video,
    )
    norm = db.normalize_identifier(identifier)
    send_telegram_admin_log(f"➕ Web Admin Added @{norm} ({amount} / {payment_method}) — synced to Website & Bot.")
    flash(f"Added @{norm} to blacklist & synced to Telegram bot!", "success")
    return redirect(url_for("admin_panel"))


@app.route("/admin/scammer/edit", methods=["POST"])
@admin_required
def admin_edit_scammer():
    verify_csrf()
    scammer_id = int(request.form.get("scammer_id", 0))
    identifier = request.form.get("identifier", "").strip()
    deal_type = request.form.get("deal_type", "").strip() or "General"
    payment_method = request.form.get("payment_method", "").strip() or "Unknown"
    payment_address = request.form.get("payment_address", "").strip()
    amount = request.form.get("amount", "").strip() or "0"
    reason = request.form.get("reason", "").strip()
    proof_video = request.form.get("proof_video", "").strip()

    if not scammer_id or not identifier or not reason:
        flash("Identifier and Reason are required.", "error")
        return redirect(url_for("admin_panel"))

    try:
        updated = db.update_scammer(
            scammer_id=scammer_id,
            identifier=identifier,
            reason=reason,
            deal_type=deal_type,
            payment_method=payment_method,
            payment_address=payment_address,
            amount=amount,
            proof_video=proof_video,
        )
        if updated:
            norm = db.normalize_identifier(identifier)
            send_telegram_admin_log(f"✏️ Web Admin Updated @{norm} — changes synced to Website & Bot.")
            flash(f"Updated @{norm} & synced to Telegram bot!", "success")
        else:
            flash("Record not found.", "error")
    except Exception as e:
        logger.error(f"Error updating scammer: {e}")
        flash("Could not update record (identifier may already exist).", "error")

    return redirect(url_for("admin_panel"))


@app.route("/admin/scammer/delete", methods=["POST"])
@admin_required
def admin_delete_scammer():
    verify_csrf()
    scammer_id = int(request.form.get("scammer_id", 0))
    removed = db.remove_scammer_by_id(scammer_id)
    if removed:
        send_telegram_admin_log(
            f"🗑️ Web Admin Deleted @{removed['identifier']} — removed from Website & Bot."
        )
        flash(f"Deleted @{removed['identifier']} from website & Telegram bot.", "info")
    else:
        flash("Record not found.", "error")
    return redirect(url_for("admin_panel"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    app.run(host="0.0.0.0", port=port, debug=False)
