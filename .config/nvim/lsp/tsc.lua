---@type vim.lsp.Config
-- The native `tsc --lsp` server (TypeScript >= 7) reads the same VS Code style
-- settings as `ts_ls`, so keep the formatting preferences in sync with
-- lsp/ts_ls.lua.
return {
  settings = {
    javascript = {
      format = {
        semicolons = "insert",
      },
    },
    typescript = {
      format = {
        semicolons = "insert",
      },
    }
  }
}
