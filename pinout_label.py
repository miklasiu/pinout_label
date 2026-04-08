import logging
from typing import Dict, Sequence, Any
import argparse
from math import ceil
from svg import SVG, mm, Rect, Text, G, Circle, Path, MoveTo, Arc, LineTo, Translate, ViewBoxSpec, Element, px
import tomllib
import subprocess
import platform
import sys
from helpers import *
from helpers import _log
from kicad_sym import *
import re
import math
from logging import getLogger, basicConfig

logger = getLogger(__name__)
MAX_RECURSION_LEVEL = 10
line_width = 0.2
font = None


def load_package(name: str) -> Dict:
    data = {}
    with open("packages.toml", "rb") as f:
        data = tomllib.load(f)

    if name not in data:
        raise KeyError(f'Package {name} is not known.')

    return data[name]


def load_chip(name: str) -> Dict:
    data = {}
    with open("chips.toml", "rb") as f:
        data = tomllib.load(f)

    return search_data(data, name)


def search_data(data: dict[str, Any], name: str, recursion_level: int = 0) -> Dict:
    if recursion_level > MAX_RECURSION_LEVEL:
        raise KeyError(f'Chip {name} was not found after following {MAX_RECURSION_LEVEL} references.')

    if name not in data:
        raise KeyError(f'Chip {name} is not known.')

    if 'see' in data[name]:
        referenced_name = data[name]['see']
        logger.debug(f'Chip {name} points to {referenced_name}')

        return search_data(data, referenced_name, recursion_level + 1)

    if data[name].get('pins') is None:
        raise RuntimeError(f'Package {name} does not define any pins in chips.toml.')

    if 'see' in data[name].get('pin_groups', ''):
        data[name]['pin_groups'] = data[data[name]['pin_groups']['see']]['pin_groups']

    return data[name]

def ga_col(col:str) -> int:
    """ Convert Grid Array column name to numerical value starting from 1.

        Args:
            col: column name.

        Returns: column number

    """
    chars = [chr(x) for x in range(ord("A"), ord("Z") + 1) if chr(x) not in ('I', 'O')]  # (P)GA doesn't use I and O
    base = len(chars)
    v = 0
    for i, l in enumerate(reversed(col)):
        try:
            n = chars.index(l) + 1
        except ValueError:
            raise ValueError(f'Grid Array column cannot use "{l}" letter.')
        v += n * base ** i
    return v


class Package:
    # https://www.amiga-stuff.com/hardware/pinnumbering.html
    PACKAGE_TYPES = ('zip', 'sip', 'dip', 'pga', 'plcc', 'qfp')
    def __init__(self, package_type: str, pin_pitch: float, width: Optional[float] = 0, height: Optional[float] = 0,
                 pin_count: Optional[int] = 0, pga_x: Optional[int] = None, pga_y: Optional[int] = None):
        if package_type not in self.PACKAGE_TYPES:
            raise ValueError(f'pin_order needs to be one of: {", ".join(self.PACKAGE_TYPES)}')
        self.package_type = package_type

        if not isinstance(pin_count, int) or pin_count <= 0:
            raise ValueError(f'pin_count must be greater than 0.')
        self.pin_count = pin_count

        if pin_pitch <= 0:
            raise ValueError(f'pin_pitch must be greater than 0.')
        self.pin_pitch = pin_pitch

        if self.package_type == 'pga' and (pga_x is None or pga_y is None):
            raise ValueError(f'For PGA packages you need to provide pga_x and pga_y parameters.')
        self.pga_x = pga_x
        self.pga_y = pga_y

        self.width = width

        if not height:
            if self.package_type == 'zip':
                self.height = (pin_count / 2 + 0.5) * self.pin_pitch
            elif self.package_type == 'sip':
                self.height = pin_count * self.pin_pitch
            elif self.package_type == 'dip':
                self.height = pin_count / 2 * self.pin_pitch
            elif self.package_type in ('plcc', 'qfp'):
                self.height = pin_count / 4 * self.pin_pitch + 1.02
                if not self.width:
                    self.width = self.height
            elif self.package_type == 'pga':
                self.height = self.pga_y * self.pin_pitch
                if not self.width:
                    self.width = self.pga_x * self.pin_pitch
            else:
                raise ValueError(f'height is required for package {self.package_type}')
        else:
            self.height = height

    def get_pin_pos(self, pin: Union[int, str]) -> Tuple[float, float, float, float, str]:
        """ Get pin position on the package.

            Args:
                pin: pin number / pin id.

            Returns:
                Tuple (x position, y position, package location if applicable).

            Raises:
                ValueError: when pin is <=0 or > self.pin_count.
                NotImplementedError: when self.package type is unknown.

        """
        if self.package_type == 'pga':
            return self._pga_pin_pos(pin)

        if pin <= 0 or pin > self.pin_count:
            raise ValueError(f'pin must be greater than 0 and less or equal to pin count ({self.pin_count})')

        if self.package_type == 'zip':
            return self._zip_pin_pos(pin)
        elif self.package_type == 'sip':
            return self._sip_pin_pos(pin)
        elif self.package_type == 'dip':
            return self._dip_pin_pos(pin)
        elif self.package_type == 'plcc':
            return self._plcc_pin_pos(pin)
        elif self.package_type == 'qfp':
            return self._qfp_pin_pos(pin)
        else:
            raise NotImplementedError(f'Package {self.package_type} pin position calculation is not implemented yet.')

    def _zip_pin_pos(self, pin:int) -> Tuple[float, float, float, float, str]:
        pin_height = ceil(self.pin_count / 2)
        y_c = (self.height - pin_height) / 2
        xs = self.width
        ys = self.pin_pitch
        if pin % 2:
            return 0, (pin - 0.5) * self.pin_pitch + y_c, xs, ys, 'l'
        else:
            return self.width, pin * self.pin_pitch + y_c, xs, ys, 'r'

    def _sip_pin_pos(self, pin:int) -> Tuple[float, float, float, float, str]:
        y_c = 0 #self.height - self.pin_count
        xs = self.width - 0.5
        ys = self.pin_pitch
        return 0, (pin - 0.5) * self.pin_pitch + y_c, xs, ys, 'l'

    def _dip_pin_pos(self, pin:int) -> Tuple[float, float, float, float, str]:
        side = self.pin_count / 2
        side_len = side * self.pin_pitch
        xs = self.width / 2 - 0.25
        ys = self.pin_pitch
        y_c = (self.height - side_len) / 2
        if pin <= self.pin_count /2:
            return 0, (pin - 0.5) * self.pin_pitch + y_c, xs, ys, 'l'
        else:
            return self.width, (self.pin_count - pin + 0.5) * self.pin_pitch + y_c, xs, ys, 'r'

    def _pga_pin_pos(self, pin:str) -> Tuple[float, float, float, float, str]:
        x_c = (self.width - self.pga_x * self.pin_pitch) / 2
        y_c = (self.height - self.pga_y * self.pin_pitch) / 2
        xs = self.pin_pitch
        ys = self.pin_pitch
        if m := re.search(r'([A-HJ-NP-Z]+)(\d+)', pin):
            col, row = m.groups()
            x = ga_col(col)
            y = self.pga_y - int(row) + 1
            return (x - 0.5) * self.pin_pitch + x_c, (y - 0.5) * self.pin_pitch + y_c, xs, ys, 'c'
        raise ValueError(f'Pin {pin} is not correct for PGA package.')

    def _plcc_pin_pos(self, pin:int) -> Tuple[float, float, float, float, str]:
        side = self.pin_count / 4
        half_side = side // 2
        shifted_pin = pin + half_side
        if shifted_pin > self.pin_count:
            shifted_pin -= self.pin_count
        return self._qfp_pin_pos(int(shifted_pin))

    def _qfp_pin_pos(self, pin:int) -> Tuple[float, float, float, float, str]:
        side = self.pin_count / 4
        side_len = side * self.pin_pitch
        x_c = (self.width - side_len) / 2
        y_c = (self.height - side_len) / 2
        xs = self.width / 2
        ys = self.pin_pitch
        if pin <= side:
            return (pin - 0.5) * self.pin_pitch + x_c, self.height, xs, ys, 'b'
        elif pin <= 2 * side:
            return self.width, (2 * side - pin + 0.5) * self.pin_pitch + y_c, xs, ys, 'r'
        elif pin <= 3 * side:
            return (3 * side - pin + 0.5) * self.pin_pitch + x_c, 0, xs, ys, 't'
        else:
            return 0, (pin - 3 * side - 0.5) * self.pin_pitch + y_c, xs, ys, 'l'

    def draw(self, mirrored: bool=False) -> Element:
        """ Draw package outline with pin 1 position marker.

            Args:
                mirrored: Draw mirrored.

            Returns: SVG element. Expects SVG user unit to be equal 1mm.

        """
        drawing = []
        m = -1 if mirrored else 1
        if self.package_type in ('zip', 'sip', 'dip'):
            drawing.append(Rect(x=-self.width if mirrored else 0, y=0, width=self.width, height=self.height))
            drawing.append(Path(d=[MoveTo(-1, 0),
                                   Arc(1, 1, 0, False, False, 1, 0),
                                   LineTo(-1, 0)],
                                fill="lightgray", stroke="none", transform=[Translate(self.width / 2 * m, 0)]))
        elif self.package_type == 'plcc':
            drawing.append(Path(d=[MoveTo(0, 0),
                                   LineTo(self.width * m, 0),
                                   LineTo(self.width * m, self.height-1),
                                   LineTo((self.width-1) * m, self.height),
                                   LineTo(0, self.height),
                                   LineTo(0, 0),
                                   ]))
            drawing.append(Circle(cx=self.width / 2 * m, cy=self.height-0.5, r=0.5, fill="lightgray", stroke="none"))
        elif self.package_type == 'qfn':
            drawing.append(Rect(x=-self.width if mirrored else 0, y=0, width=self.width, height=self.height))
            drawing.append(Circle(cx=0.5 * m, cy=self.height-0.5, r=0.5, fill="lightgray", stroke="none"))
        elif self.package_type == 'pga':
            drawing.append(Path(d=[MoveTo(0, 0),
                                   LineTo(self.width * m, 0),
                                   LineTo(self.width * m, self.height),
                                   LineTo(1 * m, self.height),
                                   LineTo(0, self.height-1),
                                   LineTo(0, 0),
                                   ]))
        else:
            raise NotImplementedError(f'Drawing of {self.package_type} packages not implemented yet.')
        return G(fill="none", stroke="black", stroke_width=line_width, elements=drawing)


def text(s:str, x: float, y:float, xs: float, ys: float, alignment: Optional[str] = 'l', box: Optional[bool] = False,
         color:str = 'black', rot:int = 0, font_weight: str = None) -> Element:
    """ Generate SVG text element with optional bounding box.

        Args:
            s: string to print.
            x: x position. Depends on alignment.
            y: y position. Depends on alignment.
            xs: x size.
            ys: y size.
            alignment: Element and text alignment. Allowed values: 'l', 'r', 't', 'b', 'c'
                       l - left, x,y points to the middle of the left side.
                       r - right, x,y points to the middle of the right side.
                       b - bottom, x,y points to the middle of the bottom side.
                       t - top, x,y points to the middle of the top side.
                       c - center, x,y points to the center.
            box: Draw a box around text if true.
            color: Text color.
            rot: Text rotation.
            font_weight: css style font-weight attribute.

        Returns: SVG element. Expects SVG user unit to be equal 1mm.

    """
    elements = []
    m = 0.03  # Margin
    fs = px(ys * .9)
    tl = measure_text_width(s, fs.value)
    logger.debug(f'Text: {s}, xs: {xs}, tl: {tl}, fs:{fs}')
    if tl > (1 - 2 * m) * xs:
        fs = px(ys * (1 - 2 * m) * xs / tl)
        logger.debug(f'  Modified fs:{fs}')
    ox = x
    oy = y
    y += 0.3 * fs.value
    if alignment == 'l':
        text_anchor = 'start'
        x += m * xs
    elif alignment == 'r':
        text_anchor = 'end'
        x -= m * xs
    elif alignment == 't':
        text_anchor = 'end'
        x -= m * xs
        rot=270 if not rot else rot
    elif alignment == 'b':
        text_anchor = 'start'
        x += m * xs
        rot=270 if not rot else rot
    elif alignment == 'c':
        text_anchor = 'middle'
    else:
        text_anchor = 'inherit'
    transform = f'rotate({rot}, {ox}, {oy})' if rot else ''
    style = f'font-weight: {font_weight}' if font_weight else ''
    elements.append(Text(text=s, x=x, y=y, font_size=fs, fill=color, stroke="none", text_anchor=text_anchor,
                         transform=transform, style=style))
    return G(fill="none", stroke=color, stroke_width=line_width, elements=elements)


def no_more_than(x:float, max:float):
    return x if x <= max else max


def radial_pin(package: Package, x: float, y: float, ys: float, loc:str, name) -> Tuple[int, float, str]:
    if package.package_type not in ('plcc', 'qfn'):
        logger.debug(f'Package is: {package.package_type} - not rotating the pin {name} text.')
        return 0, ys, loc

    xc = package.width / 2
    yc = package.height / 2

    xp = x - xc
    yp = y - yc

    a = round(math.degrees(math.atan2(yp, xp)) + 180)
    if 45 < a <= 90:
        loc = 'b'
    elif 90 < a <= 135:
        loc = 't'
        a += 180
    elif 135 < a < 225:
        a += 180
    elif 225 < a < 270:
        a += 180
        loc = 't'

    tl = measure_text_width(name, ys * .9)
    r = math.sqrt(xp**2 + yp**2)
    h = round((r - tl) / r * ys if r else ys, 2)
    logger.debug(f'Rotating the pin {name} text. ({x},{y}), a={a}, h={h})')
    return a, h, loc


def generate_label(chip_data: Dict, package: Package, name:str = None, mirrored:bool = False) -> SVG:
    font = get_font()
    pins = [get_font_style(font), package.draw(mirrored)]
    m = -1 if mirrored else 1
    if name is not None:
        rot = 90 if package.height > package.width else 0
        xs = no_more_than(0.8 * package.width, 6) if not rot else 0.8 * package.height
        ys = 0.8 * package.height if not rot else no_more_than(0.8 * package.width, 6)
        pins.append(text(s=str(name),
                         x=package.width / 2, y=package.height / 2, xs=xs, ys=ys,
                         alignment='c', color='dimgrey', rot=rot, font_weight='900'))
    if isinstance(chip_data['pins'], dict):
        for pin, pin_name in chip_data['pins'].items():
            x, y, xs, ys, loc = package.get_pin_pos(pin)
            a, h, loc = radial_pin(package, x, y, ys, loc, pin_name)
            if mirrored and loc in ('r', 'l'):
                loc = 'l' if loc == 'r' else 'r'
            pins.append(text(s=pin_name, x=x * m, y=y, xs=xs, ys=h, alignment=loc, rot=a))
            pins.append(Circle(cx=x * m, cy=y, r=.2, fill="black", stroke="none", stroke_width=line_width))
    else:
        for pin_n, pin_name in enumerate(chip_data['pins']):
            x, y, xs, ys, loc = package.get_pin_pos(pin_n + 1)
            a, h, loc = radial_pin(package, x * m, y, ys, loc, pin_name)
            if mirrored and loc in ('r', 'l'):
                loc = 'l' if loc == 'r' else 'r'
            pins.append(text(s=pin_name, x=x * m, y=y, xs=xs, ys=h, alignment=loc, rot=a))
            pins.append(Circle(cx=x * m, cy=y, r=.2, fill="black", stroke="none", stroke_width=line_width))

    return SVG(width=mm(package.width), height=mm(package.height), elements=pins,
                viewBox=ViewBoxSpec(-package.width if mirrored else 0, 0, package.width, package.height))


def sym_pin(package: Package, pin, name:str, el_type:PinElType, gr_type:PinGrType) -> Pin:
    pin_length = 7.62
    if isinstance(pin, int):
        pin += 1
    x, y, xs, ys, loc = package.get_pin_pos(pin)
    if loc == 'l':
        angle = 0
        x -= pin_length
    elif loc == 'r':
        angle = 180
        x += pin_length
    elif loc == 't':
        angle = 270
        y -= pin_length
    elif loc == 'b':
        angle = 90
        y += pin_length
    else:
        angle = 0

    if name.startswith('/'):
        gr_type = PinGrType.INVERTED
    name = re.sub(r'/(\w+)', r'~{\1}', name)
    return Pin(name, pin, round(x, 3), round(-y, 3), angle, length=pin_length, pin_el_type=el_type, pin_gr_type=gr_type)


def sym_type(name:str, chip_data:Dict) -> Tuple[PinElType, PinGrType, str]:
    el_type = PinElType.UNSPECIFIED
    gr_type = PinGrType.LINE
    gr_name = 'default'
    if 'pin_groups' in chip_data:
        for group_name, group_data in chip_data['pin_groups'].items():
            if 'pins' in group_data:
                if isinstance(group_data['pins'], (list, tuple)):
                    if name not in group_data['pins']:
                        continue
                    logger.info(f'Pin {name} belongs to group {group_name} because it is in pins list')
                else:
                    logger.debug(group_data['pins'])
                    if re.search(group_data['pins'], name) is None:
                        continue
                    logger.info(f'Pin {name} belongs to group {group_name} because it matches regex')
                gr_name = group_name
                if group_data.get('kicad_el_type') is not None:
                    try:
                        el_type = PinElType(group_data.get('kicad_el_type'))
                    except ValueError:
                        logger.warning(f'Group {group_name}.kicad_el_type {group_data.get('kicad_el_type')} is incorrect.')
                if group_data.get('kicad_gr_type') is not None:
                    try:
                        gr_type = PinGrType(group_data.get('kicad_gr_type'))
                    except ValueError:
                        logger.warning(f'Group {group_name}.kicad_gr_type {group_data.get('kicad_gr_type')} is incorrect.')

    if not name or name.lower() in ('nc', 'n/c'):
        el_type = PinElType.NO_CONNECT
    return el_type, gr_type, gr_name


def generate_lib(chip_name:str, chip_data: Dict, package: Package) -> SpectraDSNToken:
    pkg_symbol = gen_lib_symbol(chip_name, chip_data, package)
    func_symbol = gen_lib_symbol_func(chip_name, chip_data)
    symbols = [func_symbol]
    if pkg_symbol:
        symbols.append(pkg_symbol)
    return Library(symbols)


def gen_lib_symbol(chip_name:str, chip_data: dict, package: Package) -> Optional[LibrarySymbol]:
    pins = []
    footprint = ''
    pkg_width = package.width
    pkg_height = package.height
    name_at = (round(package.width / 2, 3), 2.54, 0)
    ref_at = (round(package.width / 2, 3), 5.08, 0)
    ft_at = (round(package.width / 2, 3), round(-package.height - 2.54, 3), 0)
    dt_at = (round(package.width / 2, 3), round(-package.height - 2.54, 3), 0)

    if package.package_type == 'dip':
        # convert to 10*width_in_inches, round up, convert back to mm
        width_guess = round(ceil(package.width / 2.54) * 2.54, 2)
        footprint = f'Package_DIP:DIP-{len(pins)}_W{width_guess}mm'
    elif package.package_type in ('plcc', 'qfp'):
        scale = 2.54 / package.pin_pitch
        package.pin_pitch *= scale
        package.width = package.width * scale + 2.54 * 4
        package.height = package.height * scale + 2.54 * 4
        pkg_width = package.width
        pkg_height = package.height
        name_at = (round(package.width / 2, 3), round(-package.height / 2 + 5.08, 3), 0)
        ref_at = (round(package.width / 2, 3), round(-package.height / 2 + 2.54, 3), 0)
        ft_at = (round(package.width / 2, 3), round(-package.height / 2 - 2.54, 3), 0)
        dt_at = (round(package.width / 2, 3), round(-package.height / 2 - 5.08, 3), 0)
        footprint = f'Package_LCC:PLCC-{package.pin_count}' if package.package_type != 'qfp' else ''
    else:
        return None

    if isinstance(chip_data['pins'], dict):
        pin_iterator = chip_data['pins'].items()
    else:
        pin_iterator = enumerate(chip_data['pins'])
    for pin, pin_name in pin_iterator:
        el_type, gr_type, gr_name = sym_type(pin_name, chip_data)
        pins.append(sym_pin(package, pin, pin_name, el_type, gr_type))
    return LibrarySymbol(chip_name,
                      footprint=footprint,
                      unit_symbols=[UnitSymbol(chip_name, pins, box_edges=(0, 0, pkg_width, -pkg_height))],
                      name_at=name_at,
                      ref_at=ref_at,
                      ft_at=ft_at,
                      dt_at=dt_at
    )

def gen_lib_symbol_func(chip_name, chip_data) -> LibrarySymbol:
    top_pins_match = r'vcc|vdd|vdc|vpp|\+.*v'
    bottom_pins_match = r'vee|vss|gnd|\-.*v'
    top_groups = {}
    bottom_groups = {}
    left_groups = {}
    right_groups = {}
    top_pins_cnt, bottom_pins_cnt, left_pins_cnt, right_pins_cnt = 0, 0, 0, 0
    pins = []
    pin_length = 7.62

    if isinstance(chip_data['pins'], dict):
        pin_iterator = chip_data['pins'].items()
    else:
        pin_iterator = enumerate(chip_data['pins'])
    for pin, pin_name in pin_iterator:
        el_type, gr_type, gr_name = sym_type(pin_name, chip_data)
        if isinstance(pin, int):
            pinn = pin + 1
        else:
            pinn = pin
        if pin_name.startswith('/'):
            gr_type = PinGrType.INVERTED
        pin_name = re.sub(r'/(\w+)', r'~{\1}', pin_name)
        if el_type in (PinElType.INPUT, PinElType.UNSPECIFIED):
            left_pins_cnt += 1
            if gr_name not in left_groups:
                left_groups[gr_name] = [(pinn, pin_name, el_type, gr_type)]
            else:
                left_groups[gr_name].append((pinn, pin_name, el_type, gr_type))
        elif el_type in (PinElType.OUTPUT, PinElType.TRI_STATE, PinElType.OPEN_EMITTER, PinElType.OPEN_COLLECTOR,
                         PinElType.BIDIRECTIONAL):
            right_pins_cnt += 1
            if gr_name not in right_groups:
                right_groups[gr_name] = [(pinn, pin_name, el_type, gr_type)]
            else:
                right_groups[gr_name].append((pinn, pin_name, el_type, gr_type))
        else:
            if re.search(top_pins_match, pin_name, re.I) is not None:
                top_pins_cnt += 1
                if gr_name not in top_groups:
                    top_groups[gr_name] = [(pinn, pin_name, el_type, gr_type)]
                else:
                    top_groups[gr_name].append((pinn, pin_name, el_type, gr_type))
            else:
                bottom_pins_cnt += 1
                if gr_name not in bottom_groups:
                    bottom_groups[gr_name] = [(pinn, pin_name, el_type, gr_type)]
                else:
                    bottom_groups[gr_name].append((pinn, pin_name, el_type, gr_type))

    box_height = (max(left_pins_cnt + len(left_groups), right_pins_cnt + len(right_groups)) + 6) * 2.54
    box_width = (max(top_pins_cnt + len(top_groups), bottom_pins_cnt + len(top_groups)) + 6) * 2.54

    for groups in (left_groups, right_groups, top_groups, bottom_groups):
        for group in groups.values():
            group.sort(key=lambda x: re.sub(r'(\d+)', lambda y: f'{int(y.group(1)):04d}', x[1]))

    y = -7.62
    x = -pin_length
    for gr in left_groups.values():
        for pin, pin_name, el_type, gr_type in gr:
            pins.append(Pin(pin_name, pin, round(x, 3), round(y, 3), 0, length=pin_length,
                            pin_el_type=el_type, pin_gr_type=gr_type))
            y -= 2.54
        y -= 2.54
    y = -7.62
    x = box_width + pin_length
    for gr in right_groups.values():
        for pin, pin_name, el_type, gr_type in gr:
            pins.append(Pin(pin_name, pin, round(x, 3), round(y, 3), 180, length=pin_length,
                            pin_el_type=el_type, pin_gr_type=gr_type))
            y -= 2.54
        y -= 2.54
    y = pin_length
    x = 7.62
    for gr in top_groups.values():
        for pin, pin_name, el_type, gr_type in gr:
            pins.append(Pin(pin_name, pin, round(x, 3), round(y, 3), 270, length=pin_length,
                            pin_el_type=el_type, pin_gr_type=gr_type))
            x += 2.54
        x += 2.54
    y = -box_height - pin_length
    x = 7.62
    for gr in bottom_groups.values():
        for pin, pin_name, el_type, gr_type in gr:
            pins.append(Pin(pin_name, pin, round(x, 3), round(y, 3), 90, length=pin_length,
                            pin_el_type=el_type, pin_gr_type=gr_type))
            x += 2.54
        x += 2.54
    name_at = (round(box_width / 2, 3), round(-box_height / 2 + 5.08, 3), 0)
    ref_at = (round(box_width / 2, 3), round(-box_height / 2 + 2.54, 3), 0)
    ft_at = (round(box_width / 2, 3), round(-box_height / 2 - 2.54, 3), 0)
    dt_at = (round(box_width / 2, 3), round(-box_height / 2 - 5.08, 3), 0)
    return LibrarySymbol(f'{chip_name}-functional',
                         footprint='',
                         unit_symbols=[UnitSymbol(f'{chip_name}-functional', pins, box_edges=(0, 0, box_width, -box_height))],
                         name_at=name_at,
                         ref_at=ref_at,
                         ft_at=ft_at,
                         dt_at=dt_at
                         )

def main(arguments: argparse.Namespace):
    chip_data = load_chip(arguments.chip)
    package_data = load_package(chip_data.get('package'))
    package_data['pin_count'] = package_data.get('pin_count') or len(chip_data['pins'])
    package = Package(**package_data)

    if arguments.kicad_sym:
        data = generate_lib(arguments.chip, chip_data, package)
        ext = 'kicad_sym'
    else:
        if arguments.name:
            data = generate_label(chip_data, package, arguments.chip, mirrored=arguments.mirrored)
        else:
            data = generate_label(chip_data, package, mirrored=arguments.mirrored)
        ext = 'svg'

    fn = arguments.output
    m = '-mirrored' if arguments.mirrored else ''
    if fn is None:
        fn = f'{arguments.chip}{m}.{ext}'.lower()
    if fn != '-':
        with open(fn, 'w') as output:
            output.write(str(data))
        if arguments.s:
            if platform.system() == 'Windows':
                subprocess.run(f'start {fn}', shell=True)
            elif platform.system() == 'Linux':
                subprocess.run(f'xdg-open {fn}', shell=True)
            elif platform.system() == 'Darwin':
                subprocess.run(f'open {fn}', shell=True)
    else:
        sys.stdout.write(str(data))


def cli():
    global line_width
    global font
    arg_parser = argparse.ArgumentParser()
    arg_parser.add_argument('--chip', '-c', type=str, required=True, help='Chip name/model.')
    arg_parser.add_argument('--output', '-o', type=str, default=None,
                            help='Output file name. Default $chip.svg. Use - for stdout')
    arg_parser.add_argument('-s', action='store_true',
                            help='Try to open generated file with the default program. '
                                 'Uses "start" on Windows; "xdg-open" on Linux; "open" on MacOS')
    arg_parser.add_argument('-v', action='count', default=0)
    arg_parser.add_argument('-l', type=float, default=line_width, help='Drawing line width.')
    arg_parser.add_argument('-i', action='store_true', help='Add chip ids.')
    arg_parser.add_argument('-k', '--kicad-sym', action='store_true', help='Generate Kicad Symbol Library instead.')
    arg_parser.add_argument('-n', '--name', action='store_true', help='Generate label with chip name.')
    arg_parser.add_argument('-m', '--mirrored', action='store_true', help='Generate mirrored label to be placed on the bottom side.')
    arg = arg_parser.parse_args()
    line_width = arg.l
    if arg.v > 2:
        arg.v = 2
    log_level = {0: logging.WARN, 1: logging.INFO, 2: logging.DEBUG}[arg.v]
    log_format = '%(levelname)s:%(filename)s:%(lineno)d(%(funcName)s) - %(message)s' if arg.v == 2 else '%(message)s'
    basicConfig(level=log_level, format=log_format)

    try:
        main(arg)
    except (KeyError, ValueError) as e:
        _log(f'Internal data missing or incorrect: {e}', logging.ERROR, e)
    except NotImplementedError as e:
        _log(f'Feature not implemented: {e}', logging.ERROR, e)


if __name__ == '__main__':
    cli()
