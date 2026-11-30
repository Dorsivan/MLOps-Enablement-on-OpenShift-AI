# Lab 2: worked example (prompt registry in 10 minutes)

A short, fully working demo of what Lab 2 teaches. It uses a toy prompt, so you can see the whole idea before you apply it to arbiter's 6 prompts in `../lab2.ipynb`.

**Notebook:** `lab2_example.ipynb`. Run it top to bottom in your workbench; it takes about 2 minutes.

## What it does
| Step | Code | What you'll see |
|---|---|---|
| 1. Version | `mlflow.genai.register_prompt(name="demo-greeting", template=..., commit_message=...)`, called twice | v1 (plain greeting, variable `name`) and v2 (localized, variables `name` + `language`) |
| 2. Alias | `mlflow.genai.set_prompt_alias(name, alias="production" / "staging", version=...)` | `production → v1`, `staging → v2` |
| 3. App | `greet()` loads `prompts:/demo-greeting@production` on every call, traced with `@mlflow.trace` | A v1-style answer |
| 4. Promote | Move `production` to v2 | Same code, v2-style answer (localized, emoji) |
| 5. Roll back | Move `production` back to v1 | v1-style answer again |
| 6. Lineage | `mlflow.search_traces(...)` | Each trace's tag `demo.prompt_version` is `1 / 2 / 1`, plus the auto-linked prompt (`mlflow.linkedPrompts`) |

## Expected output (shape)
```
demo-greeting: v1 vars={'name'} | v2 vars={'language', 'name'}
production -> v1: Say hello to {{name}} in one short sentence.
   staging -> v2: Greet {{name}} warmly in {{language}}, max 15 words, and add one emoji.
production = v1 -> Hello Dana, it's great to meet you!
production = v2 -> שלום דנה, כל כך שמח לפגוש אותך! 😊
production = v1 -> Hi Dana, nice to meet you!
tr-…  | demo.prompt_version = 1 | linked: [{"name": "demo-greeting", "version": "1"}]
tr-…  | demo.prompt_version = 2 | linked: [{"name": "demo-greeting", "version": "2"}]
tr-…  | demo.prompt_version = 1 | linked: [{"name": "demo-greeting", "version": "1"}]
```
The model's wording will differ. What matters is that the behaviour follows the alias.

## In the MLflow UI
- **Prompts → `demo-greeting`:** both versions with commit messages, and the `staging` / `production` aliases.
- **Experiments → `prompt-registry-demo` → Traces:** three `greet` traces, each tagged with the prompt version that served it.

## Notes
- **Variables:** templates use double braces (`{{name}}`). `format()` ignores variables that a version doesn't use, so v1 and v2 can be called the same way.
- **Caching:** `cache_ttl_seconds=0` makes the alias move visible immediately. Real services cache for a few seconds; arbiter uses `ARBITER_PROMPT_CACHE_TTL=30`.
- **Re-running:** running the notebook again just adds v3/v4… The aliases are re-pointed every run.
- **Requirements:** a valid MaaS key in `~/.maas/api-key` (from `00-setup`) and MLflow 3.10 (`labs/requirements.txt`).
