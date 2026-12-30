import chat, theme

assert chat.text_of('data: {"candidates":[{"content":{"parts":[{"text":"أهلا"},{"text":"x","thought":true}]}}]}') == "أهلا"
assert chat.text_of('data: {"candidates":[{"finishReason":"STOP"}]}') == "" == chat.text_of("")
assert chat.pick_model("تلقائي", "مرحبا", False) == theme.FAST
assert chat.pick_model("تلقائي", "ليش السيارة بتسخن؟", False) == theme.SMART
assert chat.pick_model("سريع", "ليش", True) == theme.FAST
assert theme.shift((255, 255, 255), "وردي") >= (250, 250, 250)
assert "ريان حسام" in chat.persona({"name": "سكاي"})
print("ok")
