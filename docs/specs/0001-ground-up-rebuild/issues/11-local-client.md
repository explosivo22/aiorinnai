# Slice 11: local client

Status: ready-for-agent

Spec: [0001](../../0001-ground-up-rebuild.md), Delivery item 11.

Stories: 86–90.

Read: the integration's `custom_components/rinnai/local.py`; CODING_STANDARDS.md §8.7 and §12.5.

Checked against app 5.1.1: apk-5.1.1.md §2.5 (2027-01-01). The app has no LAN control: its local API is the module's onboarding SoftAP, and nothing in it talks to TCP port 9798. The integration's `local.py` is the only reference, and it has every command story 88 lists. Its `start_recirculation` takes the duration, where the cloud's sets it with `set_recirculation_duration`; story 88's "same names" needs a shape for that, settled with the maintainer in the slice.
