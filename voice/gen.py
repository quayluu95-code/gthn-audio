import asyncio, json, os, edge_tts
cfg = json.load(open("voice/lines.json", encoding="utf-8"))
os.makedirs("voice/out", exist_ok=True)
async def main():
    for key, text in cfg["lines"].items():
        for attempt in range(3):
            try:
                c = edge_tts.Communicate(text, cfg.get("voice", "vi-VN-NamMinhNeural"), rate=cfg.get("rate", "+0%"), pitch=cfg.get("pitch", "+0Hz"))
                await c.save(f"voice/out/{key}.mp3"); print("ok", key); break
            except Exception as e:
                print("retry", key, e); await asyncio.sleep(3)
asyncio.run(main())
