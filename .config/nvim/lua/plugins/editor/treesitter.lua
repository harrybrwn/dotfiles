local langs = {
  "go", "gomod", "gosum", "gowork",
  "gotmpl", -- added in this config
  "rust",
  "python",
  "lua",
  "sql",
  "bash",
  "sh",
  "markdown",
  "nix",
  "elixir",
  "haskell",
  "c",
  "cpp",
  "asm",
  "nasm",
  "r",
  "vim",

  -- web
  "html",
  "css",
  "javascript",
  "typescript",
  "typescriptreact",
  "javascriptreact",
  "vue",
  "astro",
  "svelte",

  -- tools
  "make",
  "proto",
  "dockerfile",
  "terraform",
  "jq",
  "gitconfig",
  "gitrebase",
  "gitcommit",
  "gitignore",
  "sshconfig",
  "nginx",
  -- "tmux",
  "gpg",

  -- data
  "json", "yaml", "json5", "jsonnet", "toml", "xml",

  -- doc
  "vimdoc",
  -- misc
  "query",
  "latex",
  "gritql",
}

local function custom_parsers()
  local function build()
    local parser_configs = require('nvim-treesitter.parsers')
    parser_configs.gotmpl = {
      install_info = {
        url      = "https://github.com/ngalaiko/tree-sitter-go-template",
        revision = "master",
        branch   = "master",
        files    = { "src/parser.c" },
        --requires_generate_from_grammar = false,
      },
      tier         = 1,
      filetype     = "gotmpl",
      used_by      = { "gohtmltmpl", "gotexttmpl", "gotmpl", "yaml" },
    }
    require("nvim-treesitter.parsers").gritql = {
      install_info = {
        url      = "https://github.com/biomejs/tree-sitter-gritql",
        revision = "main",
        queries  = "queries",
      },
      tier         = 1,
      filetype     = "gritql",
    }
  end

  build()
  vim.api.nvim_create_autocmd("User", {
    pattern  = "TSUpdate",
    callback = build,
  })

  vim.filetype.add({
    extension = {
      gotmpl = 'gotmpl',
    },
    pattern = {
      [".*/templates/.*%.tpl"] = "helm",
      [".*/templates/.*%.ya?ml"] = "helm",
      ["helmfile.*%.ya?ml"] = "helm",
    },
  })

  vim.filetype.add({
    extension = {
      grit = "gritql",
    },
  })

  vim.treesitter.language.register("gritql", "gritql")
end

---@type LazyPluginSpec
return {
  -- Syntax parsers and highlighting.
  "nvim-treesitter/nvim-treesitter",
  -- For a more stable build, use 'tag = "v0.10.0"'
  branch = "main",
  -- Explicitly load for these filetypes to prevent the highlight delay that
  -- looks really ugly.
  ft = langs,
  cmd = {
    "TSUpdate",
    "TSInstall",
    "TSUninstall",
    "TSInstallFromGrammar",
    "TSLog",
  },
  build = ":TSUpdate",
  opts = {},
  config = function(_, opts)
    custom_parsers()
    vim.schedule(function()
      local ts = require("nvim-treesitter")
      local parsers = {
        "markdown_inline",
        "luadoc",
      }
      local parsernames = {}
      for _, l in pairs(langs) do
        local lang = vim.treesitter.language.get_lang(l)
        if not parsernames[lang] and lang ~= nil then
          parsers[#parsers + 1] = lang
          parsernames[lang] = true
        end
      end
      ts.install(parsers)
      ts.update(parsers)
    end)

    vim.api.nvim_create_autocmd('FileType', {
      pattern = langs,
      callback = function()
        vim.treesitter.start()
        -- skip indenting for python
        -- TODO: This should be done by setting the correct pattern, not adding
        -- overhead for every other filetype.
        -- if vim.bo.filetype == 'python' then
        --   return
        -- end
        vim.bo.indentexpr = "v:lua.require'nvim-treesitter'.indentexpr()"
      end,
    })
    require("nvim-treesitter").setup(opts)
  end,
}
