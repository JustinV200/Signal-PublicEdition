"""The rooms op group: start, read and stop a room's runs, and list what members can pick.

Rooms reaches these through `sessions room-run` and `sessions room-request`; each answers
at once, so a run is started by one op and polled by another (spec 7.8).
"""
