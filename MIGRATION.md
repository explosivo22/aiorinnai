# Migrating the Home Assistant integration from aiorinnai 0.5.1 to 0.6.0

0.6.0 is a clean break with no compatibility shims (spec 0001). This guide maps everything the integration uses to its replacement. It is updated in the same commit as each change on the `rebuild` branch, so it always matches the branch.

## Requirements

- **Python 3.12 or later.** 0.5.1 supported 3.11. Home Assistant already requires a newer Python, so the integration needs no change.

## API changes

None yet: the 0.5.1 API is unchanged until the rebuild slices replace it.
