local logger = require("util.logger")
local M = {}

--- Wrapper around require for loading plugins
--
-- If pcall(require, pluginName) fails, the error is logged and nil is returned.
-- Check for nil to handle a failed load:
--
-- ```lua
-- local avante = plugin.load("avante")
-- if avante == nil then return end
-- ```
--
-- @param pluginName string: name of the plugin to require
-- @param enable boolean: whether to load it (default true); false skips loading
-- @return table: the result of require, or nil
function M.load(props)
	props = props or {}
	props.pluginName = props.pluginName or nil
	if props.enable == nil then
		props.enable = true
	end

	if props.pluginName == nil then
		logger.error('The argument "pluginName" must be specified.')
		return nil
	end

	if not props.enable then
		logger.info(string.format('Skip loading "%s".', props.pluginName))
		return nil
	end

	local ok, package = pcall(require, props.pluginName)

	if ok then
		logger.info(string.format('Loaded "%s".', props.pluginName))
		return package
	end

	logger.error(package)
	return nil
end

return M
