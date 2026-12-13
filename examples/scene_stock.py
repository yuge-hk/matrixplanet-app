"""示例：自定义场景插件。

复制到配置目录下的 scenes/ 里，重启程序即可在「画面」下拉框看到：

    macOS:   ~/Library/Application Support/matrixplanet/scenes/stock.py
    Linux:   ~/.config/matrixplanet/scenes/stock.py
    Windows: %APPDATA%\\matrixplanet\\scenes\\stock.py
"""
import math
import time

from PIL import ImageDraw

from matrixplanet.scenes import Scene, canvas, font, footer, header, register

BASE = 1680.0


@register
class StockScene(Scene):
    key = "stock"
    title = "模拟行情"
    interval = 1.0

    def render(self, ctx):
        img = canvas()
        d = ImageDraw.Draw(img)
        header(d, "MARKET", "模拟行情 · 非真实数据")

        t = time.time()
        price = BASE + 18 * math.sin(t / 30) + 3 * math.sin(t / 3)
        chg = price - BASE
        pct = chg / BASE * 100
        color = (255, 90, 90) if chg >= 0 else (120, 255, 170)

        d.text((16, 52), "600519", font=font(20), fill=(150, 150, 160))
        d.text((110, 50), "贵州茅台", font=font(22), fill=(255, 255, 255))
        d.text((14, 78), f"{price:,.2f}", font=font(66), fill=(255, 255, 255))
        d.text((18, 158), f"{'▲' if chg >= 0 else '▼'} {chg:+.2f}   {pct:+.2f}%",
               font=font(28), fill=color)

        x0, y0, x1, y1 = 16, 210, 464, 268
        pts = []
        for i in range(80):
            v = BASE + 18 * math.sin((t - (80 - i)) / 30) + 3 * math.sin((t - (80 - i)) / 3)
            pts.append((x0 + (x1 - x0) * i / 79, y1 - (y1 - y0) * (v - (BASE - 20)) / 40))
        for i in range(len(pts) - 1):
            d.line([pts[i], pts[i + 1]], fill=color, width=2)

        footer(d, "600519 · 模拟数据", time.strftime("%H:%M:%S"))
        return img
