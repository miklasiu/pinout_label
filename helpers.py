import ttf_opensans
from svg import Style
from base64 import b64encode
from ttf_opensans import opensans, TTFFont
import inspect
from logging import getLogger, LogRecord

logger = getLogger(__name__)


TEXT_STYLE_TEMPLATE = """
    @font-face {{
      font-family: '{family}';
      font-style: normal;
      font-weight: normal;
      src: url('data:font/ttf;base64,{data}') format('truetype');
    }}
    text {{
      font-family: '{family}';
    }}
"""


def get_font_style(font: TTFFont) -> Style:
    with font.open() as ff:
        return Style(text=TEXT_STYLE_TEMPLATE.format(family=font.name, data=b64encode(ff.read()).decode()))


def get_font(weight: int = 400, italic: bool = False) -> TTFFont:
    return opensans(weight, italic)


def measure_text_width(text: str, font_size: float, weight: int = 400, italic: bool = False) -> float:
    """
    Measure the width of a text string in pixels using Pillow.
    """
    # getbbox returns int. Scale 100 up and return value /100
    font = get_font(weight, italic).imagefont(size=font_size * 100 * 1.07)  # 1.07 is just an empirical correction
    bbox = font.getbbox(text)
    width = bbox[2] - bbox[0]
    return width/100


def _log(msg: str, level: int, exc: Exception):
    caller = inspect.getinnerframes(exc.__traceback__)[-1]
    lr = LogRecord(
        args=None,
        name=logger.name,
        level=level,
        pathname=caller.filename,
        lineno=caller.lineno,
        msg=msg,
        exc_info=None,
        func=caller.function,
        sinfo=''
    )
    logger.handle(lr)