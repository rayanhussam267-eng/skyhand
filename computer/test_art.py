import art, theme

assert len(theme.POINTERS) == 10 + len(art.EXTRA)
for style in range(len(theme.POINTERS)):
    for roundness in (0, 30, 100):
        assert art._body(96, style, False, roundness).getbbox(), (style, roundness)
# the slider changes every polygon pointer (6 is the comet, which has no corners)
for style in range(len(theme.POINTERS)):
    same = art._body(96, style, False, 0).tobytes() == art._body(96, style, False, 100).tobytes()
    assert same == (style == 6), style
print("ok")
