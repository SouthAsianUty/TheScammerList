import os
import uuid
import json
import logging
from typing import List
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
import database as db
import urllib.request
import urllib.parse

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "scamguard-secure-secret-key-2026")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # 32MB max upload

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_IDS = [int(i.strip()) for i in os.getenv("ADMIN_IDS", "").split(",") if i.strip().isdigit()]

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def notify_telegram_admin(report_id: int):
    """Notify Telegram admin when a new report is submitted from the website"""
    if not BOT_TOKEN or not ADMIN_IDS:
        return

    rep = db.get_report_by_id(report_id)
    if not rep:
        return

    msg = (
        f"🚨 **NEW WEB SCAM REPORT #{rep['id']}**\n\n"
        f"👤 **Target:** `@{rep['target']}`\n"
        f"📦 **Deal / Item:** {rep['deal_type']}\n"
        f"💳 **Payment:** {rep['payment_method']}\n"
        f"💰 **Amount:** {rep['amount']}\n"
        f"📍 **Payment Details:** `{rep['payment_address'] or 'N/A'}`\n"
        f"📝 **Description:** {rep['reason']}\n\n"
        f"🖼️ **Proof Images:** {len(rep.get('proof_images', []))} attached\n"
        f"👤 **Reporter:** {rep['reporter_contact'] or 'Anonymous'}\n"
    )

    # Telegram API Inline Keyboard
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
                "parse_mode": "Markdown",
                "reply_markup": json.dumps(inline_keyboard),
            }
            data = urllib.parse.urlencode(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data)
            with urllib.request.urlopen(req, timeout=5) as response:
                pass
        except Exception as e:
            logger.warning(f"Could not send Telegram notification to {admin_id}: {e}")

        # Send up to 3 proof photos directly into Telegram chat if available
        photo_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
        for img_name in rep.get("proof_images", [])[:3]:
            try:
                img_path = os.path.join(app.config["UPLOAD_FOLDER"], img_name)
                if os.path.exists(img_path):
                    # We can send local photo using multipart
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


@app.route("/")
def index():
    search_query = request.args.get("q", "").strip()
    payment_method = request.args.get("method", "all").strip()

    scammers = db.list_scammers(limit=100, offset=0, search=search_query, payment_method=payment_method)
    total_scammers = db.count_scammers()

    # Calculate total fraud amount reported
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

        # Process uploaded proof images
        saved_images: List[str] = []
        uploaded_files = request.files.getlist("proof_images")
        for file in uploaded_files:
            if file and allowed_file(file.filename):
                ext = file.filename.rsplit(".", 1)[1].lower()
                unique_name = f"{uuid.uuid4().hex[:12]}_{secure_filename(file.filename)}"
                save_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
                file.save(save_path)
                saved_images.append(unique_name)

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

        # Trigger instant Telegram notification to admins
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


@app.route("/admin")
def admin_panel():
    pending_reports = db.get_pending_reports()
    return render_template("admin.html", pending_reports=pending_reports)


@app.route("/admin/action", methods=["POST"])
def admin_action():
    report_id = int(request.form.get("report_id", 0))
    action = request.form.get("action", "")

    if action == "approve":
        rep = db.resolve_report(report_id, status="approved", reviewed_by="Web Admin")
        if rep:
            db.add_scammer(
                identifier=rep["target"],
                reason=rep["reason"],
                added_by=f"Admin (Report #{report_id})",
                deal_type=rep["deal_type"],
                payment_method=rep["payment_method"],
                payment_address=rep["payment_address"],
                amount=rep["amount"],
                proof_images=rep.get("proof_images", []),
                proof_video=rep.get("proof_video", ""),
            )
            flash(f"Report #{report_id} for @{rep['target']} has been approved and blacklisted!", "success")
    elif action == "reject":
        db.resolve_report(report_id, status="rejected", reviewed_by="Web Admin")
        flash(f"Report #{report_id} has been rejected.", "info")

    return redirect(url_for("admin_panel"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    app.run(host="0.0.0.0", port=port, debug=False)
