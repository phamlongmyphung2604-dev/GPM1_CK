"""Thử kết nối WebSocket v3 của SSI (SDK ssi-sdk): có cần OTP không, nhận được gì.

Chạy từ thư mục gốc repo:
    python src/ssi_api/stream_probe.py            # thử KHÔNG dùng OTP
    python src/ssi_api/stream_probe.py --otp      # hỏi mã OTP lúc chạy (không lưu lại)

LƯU Ý: mỗi apiKey chỉ có 1 phiên hoạt động. Đăng nhập ở nơi khác bằng cùng key
(ví dụ chạy fetch_history.py cùng lúc) có thể làm phiên này mất hiệu lực.
Dùng ngoài giờ giao dịch thì chỉ kiểm tra được kết nối + xác nhận subscribe.
"""
import argparse
import asyncio
import getpass
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from ssi_sdk import AsyncAuth, AsyncStream, Config
from ssi_sdk.exceptions import SSIError

TZ = ZoneInfo("Asia/Ho_Chi_Minh")


async def run(args):
    load_dotenv()
    key = os.getenv("SSI_CONSUMER_ID", "").strip()
    secret = os.getenv("SSI_CONSUMER_SECRET", "").strip()
    if not key or not secret:
        sys.exit("Thiếu SSI_CONSUMER_ID / SSI_CONSUMER_SECRET trong .env")
    config = Config(client_id=os.getenv("SSI_CLIENT_ID", "").strip(),
                    api_key=key, api_secret=secret)
    otp = getpass.getpass("Nhập OTP: ").strip() if args.otp else None

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / f"stream_probe_{datetime.now(TZ):%Y%m%d_%H%M%S}.jsonl"
    count = {"data": 0, "ack": 0}

    def save(kind, payload):
        rec = {"ts": datetime.now(TZ).isoformat(timespec="milliseconds"),
               "kind": kind, "payload": str(payload)}
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def on_data(msg):
        count["data"] += 1
        save("data", msg)
        if count["data"] <= 5:
            print("DATA:", str(msg)[:300])

    def on_ack(msg):
        count["ack"] += 1
        save("ack", msg)
        print("ACK:", str(msg)[:300])

    def on_conn(ev):
        save("connection", ev)
        print("KẾT NỐI:", getattr(ev, "state", ev), getattr(ev, "error", ""))

    try:
        async with AsyncAuth(config) as auth:
            if otp:
                await auth.authenticate(otp=otp)
            else:
                await auth.authenticate()
            print("Xác thực OK")
            async with AsyncStream(auth) as stream:
                s = stream.streaming
                s.on_connection = on_conn
                s.on_data = on_data
                await s.connect()
                print("Đã kết nối WebSocket")
                for name, call in (
                    ("subscribe_symbol", lambda: s.subscribe_symbol(args.symbols, on_response=on_ack)),
                    ("subscribe_market_flag", lambda: s.subscribe_market_flag(on_response=on_ack)),
                ):
                    try:
                        await call()
                    except Exception as e:  # thử tiếp kênh còn lại
                        print(f"{name} lỗi: {e.__class__.__name__}: {e}")
                print(f"Lắng nghe {args.seconds}s...")
                await s.wait(timeout_ms=args.seconds * 1000)
    except SSIError as e:
        print(f"Lỗi SSI: {e.message} (code={e.code}, HTTP={e.status_code})")
        if not otp:
            print("Gợi ý: có thể cần OTP -> chạy lại với --otp")
        return
    print(f"Xong. Bản tin dữ liệu: {count['data']} | xác nhận subscribe: {count['ack']}")
    print(f"Log: {log_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--otp", action="store_true")
    ap.add_argument("--symbols", nargs="+", default=["SSI"])
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--out", default="data_store")
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()