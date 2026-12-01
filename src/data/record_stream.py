"""Ghi THÔ bản tin stream SSI v3 vào data_store/stream/<ngày>.jsonl.

Kênh ghi: trade của các mã trong symbols.txt, cờ phiên (ATO/LO/ATC...),
tick chỉ số VN30 và VNINDEX (nếu server cho phép).
Chạy từ thư mục gốc khoảng 8h45 mỗi phiên:   python src/data/record_stream.py
Tự dừng lúc 14:50 (giờ VN). KHÔNG chạy cùng lúc với fetch_history.py
(mỗi apiKey chỉ có 1 phiên hoạt động). Ghi raw trước, phân tích sau.
"""
import argparse
import asyncio
import dataclasses
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from ssi_sdk import AsyncAuth, AsyncStream, Config
from ssi_sdk.exceptions import SSIError

TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def to_jsonable(msg):
    """Chuyển bản tin (dict / model / dataclass) sang dạng ghi được vào JSON."""
    if isinstance(msg, dict):
        return msg
    for attr in ("model_dump", "dict"):
        fn = getattr(msg, attr, None)
        if callable(fn):
            try:
                return fn()
            except Exception:
                pass
    if dataclasses.is_dataclass(msg) and not isinstance(msg, type):
        return dataclasses.asdict(msg)
    if hasattr(msg, "__dict__"):
        return dict(vars(msg))
    return str(msg)


class Recorder:
    def __init__(self, path):
        self.f = open(path, "a", encoding="utf-8")
        self.data = 0
        self.acks = 0
        self.last = None  # thời điểm (monotonic) của bản tin dữ liệu gần nhất

    def on_data(self, msg):
        payload = to_jsonable(msg)
        is_ack = isinstance(payload, dict) and payload.get("method") == "subscribe"
        rec = {
            "recv_ts": datetime.now(TZ).isoformat(timespec="milliseconds"),
            "kind": "ack" if is_ack else "data",
            "type": type(msg).__name__,
            "payload": payload,
        }
        self.f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        if is_ack:
            self.acks += 1
        else:
            self.data += 1
            self.last = time.monotonic()
        if (self.data + self.acks) % 200 == 0:
            self.f.flush()

    def on_event(self, kind, info):
        rec = {"recv_ts": datetime.now(TZ).isoformat(timespec="milliseconds"),
               "kind": kind, "payload": str(info)}
        self.f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.f.flush()

    def close(self):
        self.f.flush()
        self.f.close()


def in_session(now):
    t = (now.hour, now.minute)
    # HOSE: 9:00-9:15 ATO và 14:30-14:45 ATC chỉ nhận lệnh, chưa có khớp liên tục
    return (9, 15) <= t < (11, 30) or (13, 0) <= t < (14, 30)


async def run(args):
    load_dotenv()
    key = os.getenv("SSI_CONSUMER_ID", "").strip()
    secret = os.getenv("SSI_CONSUMER_SECRET", "").strip()
    if not key or not secret:
        sys.exit("Thiếu SSI_CONSUMER_ID / SSI_CONSUMER_SECRET trong .env")
    symbols = [s.strip().upper() for s in Path(args.symbols).read_text(encoding="utf-8").splitlines()
               if s.strip() and not s.startswith("#")]
    config = Config(client_id=os.getenv("SSI_CLIENT_ID", "").strip(), api_key=key, api_secret=secret)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{datetime.now(TZ):%Y-%m-%d}.jsonl"
    rec = Recorder(path)
    rec.on_event("start", {"symbols": symbols, "end": args.end})
    hh, mm = map(int, args.end.split(":"))
    print(f"Ghi {len(symbols)} mã -> {path} (dừng lúc {args.end})")

    try:
        async with AsyncAuth(config) as auth:
            await auth.authenticate()
            print("Xác thực OK")
            async with AsyncStream(auth) as stream:
                s = stream.streaming
                s.on_data = rec.on_data
                s.on_connection = lambda e: (print("KẾT NỐI:", getattr(e, "state", e)),
                                             rec.on_event("connection", e))
                await s.connect()
                print("Đã kết nối WebSocket")
                for name, call in (
                    ("trade", lambda: s.subscribe_symbol_trade(symbols, on_response=lambda m: print("ACK:", m))),
                    ("cờ phiên", lambda: s.subscribe_market_flag(on_response=lambda m: print("ACK:", m))),
                    ("chỉ số", lambda: s.subscribe_index_trade(["VN30", "VNINDEX"],
                                                               on_response=lambda m: print("ACK:", m))),
                ):
                    try:
                        await call()
                    except Exception as e:
                        print(f"Subscribe {name} lỗi: {e.__class__.__name__}: {e}")
                        rec.on_event("subscribe_error", f"{name}: {e}")
                while True:
                    now = datetime.now(TZ)
                    if (now.hour, now.minute) >= (hh, mm):
                        break
                    await asyncio.sleep(30)
                    conn = getattr(s, "is_connected", "?")
                    print(f"[{now:%H:%M:%S}] dữ liệu: {rec.data} | xác nhận: {rec.acks} | kết nối: {conn}")
                    stale = rec.last is None or time.monotonic() - rec.last > 120
                    if in_session(now) and stale:
                        print("CẢNH BÁO: hơn 120 giây chưa có bản tin trong giờ giao dịch")
    except SSIError as e:
        print(f"Lỗi SSI: {e.message} (code={e.code}, HTTP={e.status_code})")
    finally:
        rec.on_event("stop", {"data": rec.data, "acks": rec.acks})
        rec.close()
        print(f"Kết thúc. Bản tin dữ liệu: {rec.data}. File: {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", default="symbols.txt")
    ap.add_argument("--out", default="data_store/stream")
    ap.add_argument("--end", default="14:50", help="HH:MM giờ VN")
    asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    main()