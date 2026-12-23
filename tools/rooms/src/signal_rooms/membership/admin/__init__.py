"""signal_rooms.membership.admin: running a room (kick, leave, roles, settings, ownership)."""

from signal_rooms.membership.admin.deps import (
    HIGH_POWER_OPS,
    LOST_CODE_TEXT,
    AdminDeps,
    AdminError,
    admin_deps,
    open_room,
)
from signal_rooms.membership.admin.deps import sign as sign_entry  # `sign` is the sub-package
from signal_rooms.membership.admin.forget import forget_room
from signal_rooms.membership.admin.read import log_page, preview, room_view
from signal_rooms.membership.admin.recovery_code import (
    commit_if_new_owner,
    forget_code,
    waiting_code,
)
from signal_rooms.membership.admin.sign import (
    RotateRequest,
    change_mode,
    change_setting,
    delete_copy_files,
    demote,
    end_room,
    kick,
    leave_room,
    opt_in,
    promote,
    recovery_finish,
    reinstate,
    rotate_owner_key,
    set_grant,
    set_powers,
    step_down,
    transfer,
)
from signal_rooms.membership.admin.status import reconcile_all, target_status

__all__ = [
    "HIGH_POWER_OPS",
    "LOST_CODE_TEXT",
    "AdminDeps",
    "AdminError",
    "RotateRequest",
    "admin_deps",
    "change_mode",
    "change_setting",
    "commit_if_new_owner",
    "delete_copy_files",
    "demote",
    "end_room",
    "forget_code",
    "forget_room",
    "kick",
    "leave_room",
    "log_page",
    "open_room",
    "opt_in",
    "preview",
    "promote",
    "reconcile_all",
    "recovery_finish",
    "reinstate",
    "room_view",
    "rotate_owner_key",
    "set_grant",
    "set_powers",
    "sign_entry",
    "step_down",
    "target_status",
    "transfer",
    "waiting_code",
]
