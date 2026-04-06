# Unofficial BeagleBoard KiCad library

Unofficial BeagleBoard library for KiCad. All boards are provided with
alternative pin functions.

Currently available boards:
* BeagleBone Black
* PocketBeagle 2

## Contributing

When adding a new board:
1. Create a symbol first, with all pins but without assigning alternative
   functions.
2. Prepare a new config in scripts/pinmaps based on documentation provided by
   BeagleBoard and TI datasheet (the latter usually has more accurate info on
   pin modes).
3. Run:

       scripts/altpins.py beagleboard.kicad_sym scripts/pinmaps/<new-pinmap>.json

Generating a separate pinmap file is easier than adding alternative pin
functions directly in kicad.

## Other

You can ask me "why are these symbols not in upstream kicad library?". Good
question! Here's a quote from one of the library maintainers to my PR adding
PocketBeagle2:

> We pick what we like. This is not something that sparks much joy for me.
> Just to many pins.

So, if you would like to upstream it -- go ahead. Just copy the code from here
and open PR to KiCad Libraries. But I will not try to contribute to KiCad
Libraries in the nearest future.

## License

This project is provided under [KiCad Libraries License](LICENSE.md).
