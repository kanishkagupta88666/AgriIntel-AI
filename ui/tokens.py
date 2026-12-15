"""Shared product tokens. Fontsource Variable 5.3.1 Latin files are OFL licensed."""
from base64 import b64encode
from functools import lru_cache
from pathlib import Path

COLORS = dict(red="#AE132A", hover="#8C0F22", charcoal="#272727", ink="#121212",
              text="#474747", muted="#595959", line="#DBDBDB", rail="#E5E5E5",
              canvas="#F3F3F3", white="#FFFFFF", focus="#005A91", good="#266611",
              warning="#9E4400", negative="#AE132A", blue="#236893")
SIZES = dict(space="12px", radius="2px", icon="18px", bar="56px", railwidth="248px",
             shadow="0 1px 3px #0002", body="14.4px", value="24px")


@lru_cache(maxsize=1)
def styles():
    rules = []
    for name in ("Roboto", "Roboto Condensed"):
        path = Path(__file__).parent / "fonts" / (name.lower().replace(" ", "-") + ".woff2")
        src = b64encode(path.read_bytes()).decode()
        rules.append(f'@font-face{{font-family:"{name}";font-weight:100 900;font-display:swap;'
                     f'src:url(data:font/woff2;base64,{src}) format("woff2")}}')
    tokens = "".join(f"--ai-{k}:{v};" for k, v in {**COLORS, **SIZES}.items())
    return "".join(rules) + ":root{" + tokens + "}"
