"""A cheap fingerprint of the active audio devices, to notice a headset coming or going.

Re-scanning PortAudio means closing every stream, so the microphone only does
that when this fingerprint changes. Windows Core Audio (pycaw), or pactl on
Linux, lists the devices in a few ms without touching any stream.
"""

from audiohub.audio import devices as device_module
from audiohub.audio.pipewire import list_objects


def endpoint_fingerprint() -> frozenset[str]:
    """Return the ids of the active audio devices.

    Returns:
        On Windows, all render and capture endpoint ids; on Linux, the input
        node names. The set changes when a headset connects or disconnects.

    Raises:
        COMError | OSError: If Windows Core Audio calls fail.
        PactlError: If pactl fails.
    """
    if device_module.USES_PIPEWIRE:
        sources = list_objects("sources")
        return frozenset(s["name"] for s in sources if not s.get("monitor_source"))
    # Imported here: the ducking package pulls in pycaw, which only exists on Windows.
    from pycaw.constants import DEVICE_STATE, EDataFlow
    from pycaw.utils import AudioUtilities

    from audiohub.audio.ducking.sessions import com_initialized

    ids: set[str] = set()
    with com_initialized():
        enumerator = AudioUtilities.GetDeviceEnumerator()
        for flow in (EDataFlow.eRender, EDataFlow.eCapture):
            endpoints = enumerator.EnumAudioEndpoints(flow.value, DEVICE_STATE.ACTIVE.value)
            ids.update(endpoints.Item(i).GetId() for i in range(endpoints.GetCount()))
    return frozenset(ids)
