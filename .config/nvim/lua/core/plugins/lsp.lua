-- TODO: Migrate this to vim.lsp.config(...)
-- local configs = require("lspconfig.configs")
-- if not configs.copilot_ollama then
--   -- TODO auto install with
--   -- go install -trimpath -ldflags '-s -w' github.com/bernardo-bruning/ollama-copilot@latest
--   configs.copilot_ollama = {
--     default_config = {
--       name = 'copilot_ollama',
--       cmd = { "ollama-copilot" },
--       filetypes = { "lua", "go", "typescript", "typescriptreact", "javascript", "yaml" },
--       root_dir = vim.fn.getcwd(),
--     },
--   }
-- end

local M = {}

function M.setup_cmp()
  local cmp = require("cmp")

  cmp.setup({
    sources = cmp.config.sources({
      { name = "nvim_lsp" },
      { name = "luasnip" },
    }),
    mapping = cmp.mapping.preset.insert({
      -- `Enter` key to confirm completion
      ["<CR>"] = cmp.mapping.confirm({ select = false }),
      -- `Tab` key to confirm completion
      ["<Tab>"] = cmp.mapping.confirm({ select = false }),
      -- ['<C-Space>'] = cmp.mapping.complete(),
      ["<C-d>"] = cmp.mapping.scroll_docs(-4),
      ["<C-u>"] = cmp.mapping.scroll_docs(4),
      ["<C-y>"] = cmp.mapping.scroll_docs(-1),
      ["<C-e>"] = cmp.mapping.scroll_docs(1),
    }),
    window = {
      completion = cmp.config.window.bordered({
        border = "single",
      }),
      documentation = cmp.config.window.bordered({
        border = "single",
        scrollbar = true,
      }),
    },
    snippet = {
      ---@param args any
      expand = function(args)
        require('luasnip').lsp_expand(args.body)
      end,
    },
    -- https://github.com/hrsh7th/nvim-cmp/issues/980
    formatting = {
      -- format = function(entry, vim_item)
      --   -- if not printed and vim_item.kind ~= "Snippet" then
      --   --   vim.print(vim_item)
      --   --   vim.print(entry)
      --   --   printed = true
      --   -- end
      --   local ELLIPSIS_CHAR = '…'
      --   local MAX_LABEL_WIDTH = 20
      --   local MIN_LABEL_WIDTH = 20
      --   local label = vim_item.abbr
      --   local truncated_label = vim.fn.strcharpart(label, 0, MAX_LABEL_WIDTH)
      --   if truncated_label ~= label then
      --     vim_item.abbr = truncated_label .. ELLIPSIS_CHAR
      --   elseif string.len(label) < MIN_LABEL_WIDTH then
      --     local padding = string.rep(' ', MIN_LABEL_WIDTH - string.len(label))
      --     vim_item.abbr = label .. padding
      --   end
      --   return vim_item
      -- end,
    },
  })

  -- `/` cmdline setup.
  cmp.setup.cmdline("/", {
    mapping = cmp.mapping.preset.cmdline(),
    sources = {
      { name = "buffer" },
    },
  })

  -- `:` cmdline setup.
  cmp.setup.cmdline(":", {
    mapping = cmp.mapping.preset.cmdline(),
    sources = cmp.config.sources({
      { name = "path" },
    }, {
      {
        name = "cmdline",
        option = {
          ignore_cmds = { "w", "wq", "Man", "!" },
        },
      },
    }),
  })

  cmp.setup.filetype("gitignore", {
    sources = {
      { name = "path" },
      { name = "buffer" },
    },
  })
  cmp.setup.filetype("markdown", {
    source = {
      { name = "path" },
      { name = "buffer" },
      { name = "emoji" },
    }
  })

  vim.lsp.config("*", { capabilities = require("cmp_nvim_lsp").default_capabilities() })
  vim.api.nvim_set_hl(0, "CmpGhostText", { link = "Comment", default = true })
end

---@param bufnr number
function M.apply_lsp_key_mappings(bufnr)
end

---@param client vim.lsp.Client
---@param bufnr number
---@param fmtgroup number
local function setup_autoformat(client, bufnr, fmtgroup)
  vim.api.nvim_clear_autocmds({
    group = fmtgroup,
    buffer = bufnr,
  })
  vim.api.nvim_create_autocmd("BufWritePre", {
    group = fmtgroup,
    buffer = bufnr,
    callback = function()
      vim.lsp.buf.format({
        name = client.name,
        bufnr = bufnr,
      })
    end,
  })
end

---@deprecated Use conform.nvim instead.
function M.setup(opts)
  local fmtgroup = vim.api.nvim_create_augroup("LspFormatting", {})
  local auto_format = opts.auto_format
  local lsp_cmds = vim.api.nvim_create_augroup('my_lsp_attach', { clear = true })

  --- Custom on_attach function that will run for every LSP that is attached.
  vim.api.nvim_create_autocmd("LspAttach", {
    group    = lsp_cmds,
    desc     = "common lsp on_attach",
    callback = function(event)
      M.apply_lsp_key_mappings(event.buf)
      local client_id = vim.tbl_get(event, 'data', 'client_id')
      local client = {}
      if client_id then
        client = vim.lsp.get_client_by_id(client_id) or {}
      end
      if
          client:supports_method("textDocument/formatting", event.buf)
          and auto_format[vim.bo.filetype]
      then
        setup_autoformat(client, opts.buf, fmtgroup)
      end
    end,
  })

  -- if not require("core.plugins.custom-editorconfig").lsp_disabled.copilot_ollama then
  --   print("copilot_ollama.setup")
  --   require('lspconfig').copilot_ollama.setup({})
  -- end
end

---@type table<string, string|false>
local native_tsc_cache = {}

--- Path of the `tsc` that serves `root`, if it is the native compiler
--- (TypeScript >= 7: supports `--lsp`, ships no `tsserver.js`). Cached per root,
--- because this spawns a process.
---@param root string
---@return string? bin
local function find_native_tsc(root)
  if native_tsc_cache[root] ~= nil then
    return native_tsc_cache[root] or nil
  end

  local bins = { vim.fs.joinpath(root, "node_modules/.bin/tsc"), "tsc" }
  for _, bin in ipairs(bins) do
    if vim.fn.executable(bin) == 1 then
      local out = vim.system({ bin, "--version" }, { text = true }):wait()
      local version = vim.version.parse(out.stdout or "")
      if out.code == 0 and version ~= nil and version.major >= 7 then
        native_tsc_cache[root] = bin
        return bin
      end
    end
  end

  native_tsc_cache[root] = false
  return nil
end

--- Project root for a TypeScript buffer, or nil when the buffer belongs to a
--- deno project (which neither `ts_ls` nor `tsc` should serve). Mirrors
--- nvim-lspconfig's root_dir for both servers, so ours can be overridden freely.
---@param bufnr integer
---@return string?
local function ts_project_root(bufnr)
  local root_markers = { "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock" }
  root_markers = vim.fn.has("nvim-0.11.3") == 1 and { root_markers, { ".git" } }
    or vim.list_extend(root_markers, { ".git" })

  local deno_root = vim.fs.root(bufnr, { "deno.json", "deno.jsonc" })
  local deno_lock_root = vim.fs.root(bufnr, { "deno.lock" })
  local project_root = vim.fs.root(bufnr, root_markers)

  if deno_lock_root and (not project_root or #deno_lock_root > #project_root) then
    return nil
  end
  if deno_root and (not project_root or #deno_root >= #project_root) then
    return nil
  end

  return project_root or vim.fn.getcwd()
end

--- `ts_ls` (typescript-language-server) wraps `tsserver`, so it only serves
--- projects whose TypeScript still ships one.
local function ts_ls_root_dir(bufnr, on_dir)
  local root = ts_project_root(bufnr)
  if root and not find_native_tsc(root) then
    on_dir(root)
  end
end

--- The native `tsc --lsp` server (TypeScript >= 7) serves everything else. Doing
--- this check here (instead of relying on nvim-lspconfig's own root_dir) keeps it
--- silent in projects without a native `tsc`.
local function tsc_root_dir(bufnr, on_dir)
  local root = ts_project_root(bufnr)
  if root and find_native_tsc(root) then
    on_dir(root)
  end
end

--- nvim-lspconfig's `tsc` cmd reads a bin path that its own root_dir caches, so
--- overriding root_dir above requires overriding cmd as well.
local function tsc_cmd(dispatchers, config)
  local bin = (config and config.root_dir and find_native_tsc(config.root_dir)) or "tsc"
  return vim.lsp.rpc.start({ bin, "--lsp", "--stdio" }, dispatchers)
end

--- TypeScript 7 is the native compiler: it ships a `tsc` binary and no
--- `tsserver.js`, so `ts_ls` falls back to its own bundled TypeScript and warns
--- about it. Pick exactly one TypeScript server per workspace: the native `tsc`
--- one where available, `ts_ls` everywhere else. Call before `vim.lsp.enable()`.
function M.setup_typescript()
  vim.lsp.config("ts_ls", { root_dir = ts_ls_root_dir })
  vim.lsp.config("tsc", { root_dir = tsc_root_dir, cmd = tsc_cmd })
end

return M
