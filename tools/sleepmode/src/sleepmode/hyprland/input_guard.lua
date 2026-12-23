local cfg = @CFG@  -- first on purpose: hyprctl reads an argument that starts with - as a flag
-- Sleep mode's input guard, run inside Hyprland by `hyprctl eval` (sleepmode.hyprland.input_watch).
-- The first real key, click or deliberate mouse move turns every monitor on and tells the
-- keeper with a `custom>>signal-sleep input: <what>` event. Media keys only get `ignored`.
-- No key code ever leaves this file. Python replaces @CFG@ with a Lua table.
if SIGNAL_SLEEP then SIGNAL_SLEEP.stop() end

local guard = { armed = false, points = {}, handles = {} }
SIGNAL_SLEEP = guard

function guard.stop()
  for _, handle in ipairs(guard.handles) do pcall(handle.remove, handle) end
  for _, timer in ipairs({ guard.arm_timer, guard.move_timer }) do pcall(timer.set_enabled, timer, false) end
  if SIGNAL_SLEEP == guard then SIGNAL_SLEEP = nil end
end

local function tell(words) hl.dispatch(hl.dsp.event("signal-sleep " .. words)) end

local function fire(what)
  if not guard.armed then return end
  guard.armed = false
  hl.dispatch(hl.dsp.dpms({ action = "enable" }))
  tell("input: " .. what)
end

-- code is the XKB keycode: the evdev code plus 8. pressed is 1 or 0.
guard.handles[1] = hl.on("input.keyboard.key", function(code, _, pressed)
  if pressed ~= 1 or not guard.armed then return end
  if cfg.ignored[code] or code > 263 then tell("ignored a media key") else fire("a key") end
end)
-- cfg.mouse is false when only a key wakes it ([input] mouse_wakes).
-- Left, right, middle and the two side buttons, then the wheel (which Hyprland binds by name).
-- `locked`: the screen may lock during sleep mode, and a click must still light the screens.
for _, key in ipairs(not cfg.mouse and {} or { "mouse:272", "mouse:273", "mouse:274", "mouse:275", "mouse:276",
  "mouse_up", "mouse_down", "mouse_left", "mouse_right" }) do
  guard.handles[#guard.handles + 1] = hl.bind(key, function() fire("a mouse button or the wheel") end,
    { non_consuming = true, ignore_mods = true, locked = true })
end

-- A deliberate move spans cfg.px across or down within cfg.window_ms, over at least 3
-- positions: a program that warps the cursor makes only 2.
local function on_move()
  local pos, points, tick = hl.get_cursor_pos(), guard.points, (guard.tick or 0) + 1
  guard.tick = tick
  while points[1] and (tick - points[1].tick) * cfg.poll_ms > cfg.window_ms do table.remove(points, 1) end
  local last = points[#points]
  if not pos or (last and last.x == pos.x and last.y == pos.y) then return end
  points[#points + 1] = { tick = tick, x = pos.x, y = pos.y }
  local x1, x2, y1, y2 = pos.x, pos.x, pos.y, pos.y
  for _, p in ipairs(points) do
    x1, x2, y1, y2 = math.min(x1, p.x), math.max(x2, p.x), math.min(y1, p.y), math.max(y2, p.y)
  end
  if #points >= 3 and math.max(x2 - x1, y2 - y1) >= cfg.px then fire("the mouse moving") end
end

guard.arm_timer = hl.timer(function()
  guard.armed = true
  guard.points = {}
end, { timeout = cfg.grace_ms, type = "oneshot" })
if cfg.mouse then
  guard.move_timer = hl.timer(on_move, { timeout = cfg.poll_ms, type = "repeat" })
end
