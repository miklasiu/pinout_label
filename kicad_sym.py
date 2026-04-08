# Library to export data as Kicad 6+ kicad_sym format
from typing import Iterable, Optional, Union, Tuple
from datetime import date
GENERATOR_ID = 'pinout_label'
from logging import getLogger, basicConfig, DEBUG
import enum
from enum import auto

if 'StrEnum' not in dir(enum):
    class StrEnum(str, enum.Enum):
        def _generate_next_value_(name, start, count, last_values):
            return name.lower()

        def __str__(self):
            return self.value
else:
    from enum import StrEnum


logger = getLogger(__name__)


class TextJustify(StrEnum):
    LEFT = auto()
    RIGHT = auto()
    TOP = auto()
    BOTTOM = auto()


class PinElType(StrEnum):
    INPUT = auto()
    OUTPUT = auto()
    BIDIRECTIONAL = auto()
    TRI_STATE = auto()
    PASSIVE = auto()
    FREE = auto()
    UNSPECIFIED = auto()
    POWER_IN = auto()
    POWER_OUT = auto()
    OPEN_COLLECTOR = auto()
    OPEN_EMITTER = auto()
    NO_CONNECT = auto()


class PinGrType(StrEnum):
    LINE = auto()
    INVERTED = auto()
    CLOCK = auto()
    INVERTED_CLOCK = auto()
    INPUT_LOW = auto()
    CLOCK_LOW = auto()
    OUTPUT_LOW = auto()
    EDGE_CLOCK_HIGH = auto()
    NON_LOGIC = auto()


class SpectraDSNToken:
    def __init__(self, component_id:str, key: Optional[str],
                 value: Optional[Union[str, Iterable[Union[str, 'SpectraDSNToken']]]] = None,
                 inline: bool = False, quotes: bool = False):
        self.id = component_id
        self.key = key
        self.level = 0
        if value:
            if isinstance(value, Iterable) and not isinstance(value, str):
                self.values = list(value)
            else:
                self.values = [value]
        else:
            self.values = []
        self.inline = inline
        self.quotes = quotes

    def set_level(self, level):
        self.level = level
        logger.debug(f'Setting {self.__class__.__name__} level {self.level}')

    def __str__(self):
        if not self.inline:
            s = f'{' ' * 2 * self.level}({self.id}'
        else:
            s = f'({self.id}'
        if self.key:
            s += f' "{self.key}"' if self.quotes else f' {self.key}'
        logger.debug(f'I am {self.__class__.__name__} at level {self.level}')
        value = None
        for value in self.values:
            logger.debug(f'sub element is {value.__class__.__name__}')
            if isinstance(value, SpectraDSNToken):
                s += '' if value.inline else '\n'
            if isinstance(value, Iterable) and not isinstance(value, str):
                for x in value:
                    x.set_level(self.level + 1)
                s += ' '.join(map(str, value))
            elif isinstance(value, str):
                s += f' "{value}"' if self.quotes else f' {value}'
            else:
                value.set_level(self.level + 1)
                if value.inline:
                    s += ' '
                s += f'{value}'
        s += f')' if (isinstance(value, SpectraDSNToken) and value.inline) or isinstance(value, str) else f'\n{' ' * 2 * self.level})'
        return s


class NameValue(SpectraDSNToken):
    def __init__(self, name, value, quotes: bool = False, inline: bool = True):
        super().__init__(component_id=name, key=None, value=value, inline=inline, quotes=quotes)


class TextEffects(SpectraDSNToken):
    def __init__(self, hide:bool = False, face:str = None, size:float = 1.27, thickness:float = None, bold:bool = False,
                 italic:bool = False, justify:str = None, inline:bool = False):
        font = []
        if face:
            font.append(NameValue('face', face))
        font.append(NameValue('size', f'{size} {size}'))
        if thickness:
            font.append(NameValue('thickness', str(thickness)))
        if bold:
            font.append('bold')
        if italic:
            font.append('italic')
        values = [NameValue('font', font)]
        if justify:
            values.append(NameValue('justify', justify))
        if hide:
            values.append('hide')
        super().__init__(component_id='effects', key=None, inline=inline, quotes=False, value=values)


class Stroke(SpectraDSNToken):
    def __init__(self, width:float = 0.127, stroke_type:str = 'default', color=(0, 0, 0, 0)):
        super().__init__(component_id='stroke', key=None, inline=False, quotes=False,
                         value=[
                             NameValue('width', f'{width}'),
                             NameValue('type', stroke_type),
                             NameValue('color', ' '.join(map(str, color)))
                         ])


class PolyLine(SpectraDSNToken):
    def __init__(self, points = Iterable[Tuple[float, float]], stroke_width=0.127):
        polyline = [
            NameValue('pts', [NameValue('xy', f'{p[0]} {p[1]}', inline=False) for p in points], inline=False),
            Stroke(stroke_width),
            NameValue('fill', NameValue('type', 'none'), inline=False),
        ]
        super().__init__(component_id='polyline', key=None, inline=False, quotes=False, value=polyline)



class Property(SpectraDSNToken):
    def __init__(self, symbol, name, value):
        self.symbol = symbol
        self.property_id = len(self.symbol.property_objects)
        self.symbol.property_objects.append(self)
        logger.debug(f'New Property. Me: {self.property_id}, total: {len(self.symbol.property_objects)}')
        values = [NameValue('id', str(self.property_id))]
        if value:
            if isinstance(value, str):
                values = [value] + values
            else:
                values = value[0:1] + values + value[1:]
        super().__init__(component_id='property', key=name, value=values, quotes=True)

    def __del__(self):
        self.symbol.property_objects.remove(self)


class LibrarySymbol(SpectraDSNToken):
    def __init__(self, name, reference='U', footprint='', datasheet='',
                 unit_symbols: Iterable['UnitSymbol'] = (),
                 name_at=(0, 0, 0), ref_at=(0, 0, 0), ft_at=(0, 0, 0), dt_at=(0, 0, 0)):
        self.property_objects = []
        tokens = [
            NameValue('pin_names', NameValue('offset', '0.254')),
            NameValue('in_bom', 'yes'),
            NameValue('on_board', 'yes'),
            Property(symbol = self, name='Reference',
                     value=[reference,
                            NameValue('at', f'{' '.join(map(str, ref_at))}'),
                            TextEffects(),
                        ]),
            Property(symbol = self, name='Value',
                     value=[name,
                            NameValue('at', f'{' '.join(map(str, name_at))}'),
                            TextEffects(),
                        ]),
            Property(symbol = self, name='Footprint',
                     value=[footprint,
                            NameValue('at', f'{' '.join(map(str, ft_at))}'),
                            TextEffects(italic=True, hide=True),
                        ]),
            Property(symbol = self, name='Datasheet',
                     value=[datasheet,
                            NameValue('at', f'{' '.join(map(str, dt_at))}'),
                            TextEffects(italic=True, hide=True),
                        ]),
            Property(symbol = self, name='ki_keywords',
                     value=[
                         name,
                         NameValue('at', f'{' '.join(map(str, (0, 0, 0)))}'),
                         TextEffects(italic=True, hide=True),
                     ]),
            Property(symbol = self, name='ki_locked',
                     value=[
                         '',
                         NameValue('at', f'{' '.join(map(str, (0, 0, 0)))}'),
                         TextEffects(italic=True, hide=True),
                     ]),
            Property(symbol = self, name='ki_fp_filters',
                     value=[
                         footprint,
                         NameValue('at', f'{' '.join(map(str, (0, 0, 0)))}'),
                         TextEffects(italic=True, hide=True),
                     ]),
        ]
        for us in unit_symbols:
            tokens.append(us)
        super().__init__(component_id='symbol', key=name, value=tokens, inline=False, quotes=True)


class Pin(SpectraDSNToken):
    def __init__(self, name:str, number:int, x:float, y:float, angle:int, pin_el_type:str = PinElType.UNSPECIFIED,
                 pin_gr_type:str = PinGrType.LINE, length:float = 7.62):

        super().__init__('pin', str(pin_el_type), [
            str(pin_gr_type),
            NameValue('at', f'{x} {y} {angle}'),
            NameValue('length', str(length)),
            NameValue('name', [name, TextEffects(inline=True)], quotes=True, inline=False),
            NameValue('number', [str(number), TextEffects(inline=True)], quotes=True, inline=False)
        ])


class UnitSymbol(SpectraDSNToken):
    def __init__(self, name:str, pins: Iterable[Pin], box_edges=(.0, .0, 2.54, 2.54), unit:int=0, style:int=1):
        x1, y1, x2, y2 = box_edges
        box = PolyLine(points=((x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)))
        super().__init__('symbol', f'{name}_{unit}_{style}', value=[box] + list(pins), quotes=True)


class Library(SpectraDSNToken):
    def __init__(self, library_symbols: Iterable[LibrarySymbol]):
        library_components = [
            NameValue('version', '20211014'),
            NameValue('generator', GENERATOR_ID),
        ] + list(library_symbols)
        super().__init__(component_id='kicad_symbol_lib', key=None, value=library_components, inline=True)


if __name__ == '__main__':
    basicConfig(level=DEBUG, format='line: %(lineno)s: %(message)s')
    print(Library([LibrarySymbol('test_device', unit_symbols= [
        UnitSymbol('test_device', [
            Pin('test', 1, 1.1, 2.2, 180),
            Pin('test2', 2, 2.2, 1.1, 0),
        ])
    ])]))
