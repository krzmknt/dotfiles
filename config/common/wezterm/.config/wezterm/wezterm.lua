local wezterm = require("wezterm")
local act = wezterm.action
local config = {}

if wezterm.config_builder then
	config = wezterm.config_builder()
end

-----------------------------
-- opacity control
-----------------------------
local opacity_step = 0.1
local min_opacity = 0.1
local max_opacity = 1.0

wezterm.on("increase-opacity", function(window, _)
	local overrides = window:get_config_overrides() or {}
	local current = overrides.window_background_opacity or 1.0
	local new_opacity = math.min(current + opacity_step, max_opacity)
	overrides.window_background_opacity = new_opacity
	overrides.text_background_opacity = new_opacity
	window:set_config_overrides(overrides)
end)

wezterm.on("decrease-opacity", function(window, _)
	local overrides = window:get_config_overrides() or {}
	local current = overrides.window_background_opacity or 1.0
	local new_opacity = math.max(current - opacity_step, min_opacity)
	overrides.window_background_opacity = new_opacity
	overrides.text_background_opacity = new_opacity
	window:set_config_overrides(overrides)
end)

-----------------------------
-- general
-----------------------------
config.automatically_reload_config = true

-- Open straight into tmux: attach to the running server, or start one, which
-- restores the last tmux-continuum save. An interactive login zsh, so .zshrc's
-- TMUX_TMPDIR points tmux at the same socket as a shell would. If tmux cannot
-- start, fall back to a plain shell instead of closing the window.
config.default_prog = { "/bin/zsh", "-lic", "tmux attach-session || tmux new-session || exec zsh -l" }
config.default_cursor_style = "SteadyBar"

-----------------------------
-- window
-----------------------------
config.adjust_window_size_when_changing_font_size = false
config.window_padding = {
	left = 5,
	right = 5,
	top = 5,
	bottom = 5,
}
config.window_decorations = "RESIZE"

config.keys = {
	{
		key = "n",
		mods = "SHIFT|CTRL",
		action = wezterm.action.TogglePaneZoomState,
	},
	-- Opacity controls
	{
		key = "UpArrow",
		mods = "CTRL|SHIFT",
		action = act.EmitEvent("increase-opacity"),
	},
	{
		key = "DownArrow",
		mods = "CTRL|SHIFT",
		action = act.EmitEvent("decrease-opacity"),
	},
}

-- CTRL+SHIFT+H/L: move current tmux window left/right (sends C-q, then C-h or >)
-- Sent as one string: mixing SendKey and SendString can deliver them out of order.
for key, dir in pairs({ h = "\x08", l = ">" }) do
	table.insert(config.keys, {
		key = key,
		mods = "CTRL|SHIFT",
		action = act.SendString("\x11" .. dir),
	})
end

-- CTRL+SHIFT+T/W: new / kill tmux session, the session versions of Ctrl+T / Ctrl+W
-- (sends C-q, then T or X). Replaces WezTerm's own new-tab / close-tab on these keys.
for key, tmux_key in pairs({ t = "T", w = "X" }) do
	table.insert(config.keys, {
		key = key,
		mods = "CTRL|SHIFT",
		action = act.SendString("\x11" .. tmux_key),
	})
end

-- CMD+SHIFT+J/K: switch to previous/next tmux session (sends C-q, then ( or ))
for key, dir in pairs({ j = "(", k = ")" }) do
	table.insert(config.keys, {
		key = key,
		mods = "CMD|SHIFT",
		action = act.SendString("\x11" .. dir),
	})
end

-- CMD+1..9: select tmux window N (sends tmux prefix C-q, then N)
for i = 1, 9 do
	table.insert(config.keys, {
		key = tostring(i),
		mods = "CMD",
		action = act.Multiple({
			act.SendKey({ key = "q", mods = "CTRL" }),
			act.SendKey({ key = tostring(i) }),
		}),
	})
end

-----------------------------
-- background
-----------------------------
-- https://wezfurlong.org/wezterm/colorschemes/b/index.html#blazer-gogh
-- config.color_scheme = 'Ollie'
config.color_scheme = "Argonaut"

config.colors = {
	cursor_bg = "#ccaa00", -- cursor background
	cursor_fg = "#000000", -- cursor foreground (text under the cursor)
	cursor_border = "#ccaa00", -- cursor border
}

-----------------------------
-- local settings
-----------------------------
-- Load local.lua if exists (not tracked by git)
-- To customize opacity/blur settings, create local.lua:
--
--   return function(config)
--       config.text_background_opacity = 0.7
--       config.window_background_opacity = 0.7
--       config.macos_window_background_blur = 0
--   end
--
local ok, local_config = pcall(require, "local")
if ok then
	local_config(config)
end

-----------------------------
-- tab bar
-----------------------------
config.hide_tab_bar_if_only_one_tab = true

-----------------------------
-- cursor
-----------------------------
config.hide_mouse_cursor_when_typing = true

-----------------------------
-- font
-----------------------------
config.font_size = 12
-- Homebrew installs Maple Mono as a variable font (MapleMono[wght].ttf).
-- WezTerm reads it fine when it scans the files itself, but the macOS font
-- lookup may not offer it as "Maple Mono" Regular, so scan the font
-- folders directly; the system lookup still covers everything else.
if wezterm.target_triple:find("darwin") then
	config.font_dirs = { wezterm.home_dir .. "/Library/Fonts", "/Library/Fonts" }
end
config.font = wezterm.font_with_fallback({
	"Maple Mono",
	"Noto Sans CJK JP", -- FallBack fonts
	"Noto Serif CJK JP",
})
config.cell_width = 1.0
config.line_height = 1.2

-----------------------------
-- color
-----------------------------
-- config.color_scheme = 'AdventureTime'
-- config.color_scheme = 'OneHalfDark'

return config
