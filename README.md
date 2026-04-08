Chip Pinout Label Generator
---------------------------

I decided to create this after seeing [this label](https://www.sparkfun.com/pin-map-sticker-for-atmega328-with-optiboot.html) on Sparkfun.
I wanted them for my chips, but there are not many available, although labels are inexpensive you'd have to pay for the shipment and wait...

Once I had pin numbers and names I thought it would be nice not to have to re-create KiCad symbols manually.

Once I had KiCad symbols I thought it would be nice to group pins by function...

Once I had pin functions I thought it would be nice to color pins by function...(still TODO)

Now I think it would be nice to finish it sometime... The core works though - you can generate and print labels. Generally SIP, ZIP, DIP packages work well,
PLCC - mirrored is wrong and not sure if PGA is even useful (but it works).
SIP is great for pin headers too.

Do I need to describe data files syntax, or is it clear enough?

>I plan to be able to load chip data from external files. For now edit chip.toml and packages.toml to add your chips.

>[Inkscape](https://inkscape.org/) does not support embedded fonts. You either open generated SVG files in web browsers or install [Open Sans](https://fonts.google.com/specimen/Open+Sans) manually in your OS.

    python .\pinout_label.py -h
    usage: pinout_label.py [-h] --chip CHIP [--output OUTPUT] [-s] [-v] [-l L] [-i] [-k] [-n] [-m]
    
    options:
      -h, --help            show this help message and exit
      --chip CHIP, -c CHIP  Chip name/model.
      --output OUTPUT, -o OUTPUT
                            Output file name. Default $chip.svg. Use - for stdout
      -s                    Try to open generated file with the default program. Uses "start" on Windows; "xdg-open" on Linux; "open" on MacOS
      -v                    Be verbose, -vv to be more verbose.
      -l L                  Drawing line width.
      -k, --kicad-sym       Generate Kicad Symbol Library instead.
      -n, --name            Generate label with chip name.
      -m, --mirrored        Generate mirrored label to be placed on the bottom side.

Example:

    python .\pinout_label.py -c MC6809E

will create mc6809e.svg file

![MC6809e](doc/mc6809e.svg)

witch can be later printed in 100% zoom and [glued](https://www.google.com/search?q=Klej+w+sztyfcie+Glue+Stick) to your chips:

![prototype](doc/proto.jpg)
