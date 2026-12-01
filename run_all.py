import os
import subprocess
import sys
import time

def main():
    port = os.environ.get("PORT", "5050")
    print(f"🚀 Starting TheScammerList Web Portal (port {port}) & Telegram Bot...", flush=True)
    
    bot_proc = subprocess.Popen([sys.executable, "-u", "bot.py"])
    web_proc = subprocess.Popen([sys.executable, "-u", "web_app.py"])

    print("\n✅ TheScammerList is live!", flush=True)
    print(f"🌐 Web Portal listening on port: {port}", flush=True)
    print("🤖 Telegram Bot: https://t.me/TheScammerListBot", flush=True)
    print("Press Ctrl+C to stop both services.\n")

    try:
        while True:
            if bot_proc.poll() is not None:
                print("⚠️ Bot process stopped. Restarting in 2 seconds...")
                time.sleep(2)
                bot_proc = subprocess.Popen([sys.executable, "bot.py"])
            if web_proc.poll() is not None:
                print("⚠️ Web process stopped. Restarting in 2 seconds...")
                time.sleep(2)
                web_proc = subprocess.Popen([sys.executable, "web_app.py"])
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Stopping services...")
        bot_proc.terminate()
        web_proc.terminate()
        bot_proc.wait()
        web_proc.wait()
        print("Done.")

if __name__ == "__main__":
    main()
