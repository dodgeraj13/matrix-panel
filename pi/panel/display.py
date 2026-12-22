"""The only file that touches the LED hardware."""

import os


class LedPanel:
    """Adafruit 64x64 panel on the RGB Matrix Bonnet."""

    def __init__(self, config):
        from rgbmatrix import RGBMatrix, RGBMatrixOptions

        options = RGBMatrixOptions()
        options.rows = 64
        options.cols = 64
        options.hardware_mapping = config["hardware_mapping"]
        options.gpio_slowdown = config["gpio_slowdown"]
        # The Zero has one core, shared with the panel's refresh thread. Fewer
        # colour bits and a capped refresh rate leave time for everything else.
        options.pwm_bits = config["pwm_bits"]
        options.limit_refresh_rate_hz = config["limit_refresh_hz"]
        options.drop_privileges = False
        self.matrix = RGBMatrix(options=options)
        self.canvas = self.matrix.CreateFrameCanvas()

    def show(self, frame, brightness):
        if brightness <= 0:
            self.canvas.Clear()
        else:
            self.canvas.brightness = min(100, brightness)
            try:
                self.canvas.SetImage(frame)
            except Exception:
                # Some Pillow versions break the fast path.
                self.canvas.SetImage(frame, unsafe=False)
        self.canvas = self.matrix.SwapOnVSync(self.canvas)


class SimPanel:
    """For a computer without a panel: writes what would be shown to a PNG."""

    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, "panel.png")

    def show(self, frame, brightness):
        from PIL import Image

        dimmed = frame.point(lambda v: v * max(0, min(100, brightness)) // 100)
        dimmed.resize((384, 384), Image.NEAREST).save(self.path)
