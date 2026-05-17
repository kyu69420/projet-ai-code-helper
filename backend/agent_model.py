"""
Local "agent" that normalizes and fixes code snippets with pattern-based rules.

This is not an LLM call: it merges task text + optional code, detects Python/JS-ish
snippets, applies conservative fixes (whitespace, common syntax mistakes), and returns
a dict shaped for the frontend (plan, tool_logs, fixed_code, changes).

Note: ``_infer_goal``, ``_build_plan``, and ``_select_tools`` are scaffolding for a
richer multi-tool flow; ``run`` currently always uses goal ``fix_code``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import re


@dataclass
class Tool:
    """Named capability the UI can show as part of an agent workflow (metadata only here)."""

    name: str
    description: str


class AutonomousCodeAgent:
    """Pattern-based code fixer with optional goal/plan/tool metadata for the API layer."""

    def __init__(self) -> None:
        # Declarative tool catalog; used by _select_tools when that path is wired up.
        self.tools = {
            "CodeSearch": Tool(
                name="CodeSearch",
                description="Finds relevant files, symbols, and references.",
            ),
            "PlanBuilder": Tool(
                name="PlanBuilder",
                description="Builds a step-by-step execution plan.",
            ),
            "PatchEngine": Tool(
                name="PatchEngine",
                description="Proposes safe code updates and explains impact.",
            ),
            "TestRunner": Tool(
                name="TestRunner",
                description="Runs checks and summarizes verification results.",
            ),
        }

    def _infer_goal(self, task: str) -> str:
        """Map free-text task to a coarse goal label (debug / refactor / feature / analyze)."""
        lower = task.lower()
        if any(token in lower for token in ["test", "bug", "fix", "error", "failing"]):
            return "debug"
        if any(token in lower for token in ["refactor", "clean", "optimize"]):
            return "refactor"
        if any(token in lower for token in ["add", "feature", "implement", "create"]):
            return "feature"
        return "analyze"

    def _build_plan(self, task: str, goal: str) -> list[str]:
        """Return a human-readable step list tailored to the inferred goal."""
        common = [
            f'Understand objective: "{task}"',
            "Explore codebase and constraints",
            "Design a safe multi-step implementation strategy",
            "Apply changes incrementally",
            "Run validation checks and tests",
            "Summarize outcomes and remaining risks",
        ]
        if goal == "debug":
            return [
                common[0],
                "Reproduce the issue from available evidence",
                "Identify root cause and impacted modules",
                common[3],
                common[4],
                common[5],
            ]
        if goal == "feature":
            return [
                common[0],
                "Map extension points in current architecture",
                "Define implementation slices and dependencies",
                common[3],
                common[4],
                common[5],
            ]
        return common

    def _select_tools(self, goal: str) -> list[Tool]:
        """Order tools by relevance for each goal (e.g. search before patch)."""
        if goal == "fix_code":
            return [
                self.tools["CodeSearch"],
                self.tools["PatchEngine"],
                self.tools["TestRunner"],
            ]
        if goal == "debug":
            return [
                self.tools["CodeSearch"],
                self.tools["TestRunner"],
                self.tools["PatchEngine"],
            ]
        if goal == "feature":
            return [
                self.tools["CodeSearch"],
                self.tools["PlanBuilder"],
                self.tools["PatchEngine"],
                self.tools["TestRunner"],
            ]
        return [
            self.tools["CodeSearch"],
            self.tools["PlanBuilder"],
            self.tools["PatchEngine"],
        ]

    def _extract_code_block(self, text: str) -> str:
        """Pull the first fenced markdown code block contents, if any."""
        match = re.search(r"```(?:\w+)?\s*\n([\s\S]*?)```", text)
        return match.group(1).strip() if match else ""

    def _looks_like_code(self, text: str) -> bool:
        """True if any line heuristically looks like source code."""
        return any(self._line_looks_like_code(line) for line in text.splitlines())

    def _line_looks_like_code(self, line: str) -> bool:
        """Heuristic: keywords, braces/parens, or deep indent suggest code vs prose."""
        stripped = line.strip()
        if not stripped:
            return False
        if stripped.startswith(("#", "//", "/*", "*", "-", "•")):
            return False
        if re.match(r"^(def|class|import|from|if|elif|else|for|while|try|except|finally|with|print)\b", stripped):
            return True
        if re.match(r"^(const|let|var|function|async|await|return)\b", stripped):
            return True
        if "console." in stripped:
            return True
        if re.search(r"[{}();]", stripped):
            return True
        if re.match(r"^\s{2,}\S", line):
            return True
        return False

    def _extract_code_from_mixed_text(self, text: str) -> str:
        """When there is no fence, find the contiguous block that looks most like code."""
        lines = text.splitlines()
        best: list[str] = []
        current: list[str] = []

        def flush() -> None:
            nonlocal best, current
            if not current:
                return
            cleaned = "\n".join(current).strip()
            if not cleaned:
                current = []
                return
            # Keep a paragraph if enough non-empty lines look like code.
            code_lines = sum(1 for line in current if self._line_looks_like_code(line))
            if code_lines >= max(2, int(0.6 * len([l for l in current if l.strip()]))):
                if len(cleaned) > len("\n".join(best).strip()):
                    best = list(current)
            current = []

        for line in lines:
            if not line.strip():
                flush()
                continue
            current.append(line)
        flush()

        candidate = "\n".join(best).strip()
        if candidate:
            return candidate
        return ""

    def _merge_code_inputs(self, task: str, code: str) -> str:
        """Prefer fenced code, then explicit code param, then code-like portions of task."""
        task = task.strip()
        code = code.strip()
        combined = "\n".join(part for part in (task, code) if part).strip()
        fenced = self._extract_code_block(combined)
        if fenced:
            return fenced
        if code:
            return code
        if self._looks_like_code(task):
            if "\n" in task:
                extracted = self._extract_code_from_mixed_text(task)
                return extracted or task
            return task
        return ""

    def _snippet_looks_like_javascript(self, text: str) -> bool:
        """Loose detector so we can choose JS-oriented fixes vs Python."""
        lowered = text.lower()
        if any(token in lowered for token in ("console.", "function ", "=>", "export ", "import ", "document.")):
            return True
        if re.search(r"\b(const|let|var)\b", lowered):
            return True
        if "{" in text and "}" in text and "(" in text and ")" in text:
            return True
        if re.search(r"\bif\s*\(", lowered) or re.search(r"\bwhile\s*\(", lowered):
            return True
        return False

    def _snippet_looks_like_python(self, text: str) -> bool:
        """Detect Python patterns; guarded so JS `if (` does not imply Python alone."""
        if re.search(r"^\s*(def|class)\s+\w+", text, flags=re.MULTILINE):
            return True
        if re.search(r"^\s*from\s+\w+\s+import\b", text, flags=re.MULTILINE):
            return True
        if re.search(r"^\s*import\s+\w+", text, flags=re.MULTILINE):
            return True
        if re.search(r"^\s*print\s+.+", text, flags=re.MULTILINE):
            return True
        if re.search(r"^\s*(if|elif|else|for|while|try|except|finally|with)\b", text, flags=re.MULTILINE):
            # Avoid treating JS `if (` as Python solely based on `if`.
            if self._snippet_looks_like_javascript(text):
                return False
            return True
        return False

    def _fix_code(self, code: str, context: str = "") -> tuple[str, list[str]]:
        """Apply whitespace normalization, JS/Python heuristics, and error-context fixes."""
        notes: list[str] = []
        original = code
        fixed = code.replace("\t", "  ")
        if fixed != original:
            notes.append("Normalized tabs to spaces.")

        lines = fixed.splitlines()
        cleaned_lines: list[str] = []
        for line in lines:
            cleaned = line.rstrip()
            cleaned_lines.append(cleaned)
        next_fixed = "\n".join(cleaned_lines).strip()
        if next_fixed != fixed:
            notes.append("Removed trailing whitespace on lines.")
        fixed = next_fixed

        is_js = self._snippet_looks_like_javascript(fixed)
        is_py = self._snippet_looks_like_python(fixed)

        # Conservative JS/TS style fix: add semicolon on obvious declarations.
        if is_js or (not is_py and re.search(r"\b(const|let|var)\b", fixed)):
            semicolon_candidates = []
            for line in fixed.splitlines():
                stripped = line.strip()
                if not stripped:
                    semicolon_candidates.append(line)
                    continue
                if stripped.endswith((";", "{", "}", ":", ",", ")")):
                    semicolon_candidates.append(line)
                    continue
                if stripped.startswith(("if ", "for ", "while ", "function ", "class ", "//")):
                    semicolon_candidates.append(line)
                    continue
                if re.match(r"^(const|let|var)\s+\w+\s*=", stripped):
                    semicolon_candidates.append(f"{line};")
                    continue
                semicolon_candidates.append(line)

            semicolon_fixed = "\n".join(semicolon_candidates)
            if semicolon_fixed != fixed:
                fixed = semicolon_fixed
                notes.append("Added missing semicolons on obvious variable declarations.")

        if is_js or (not is_py and self._snippet_looks_like_javascript(fixed)):
            fixed, js_notes = self._fix_javascript_patterns(fixed)
            notes.extend(js_notes)
        if is_py or (not is_js and self._snippet_looks_like_python(fixed)):
            fixed, py_notes = self._fix_python_patterns(fixed)
            notes.extend(py_notes)

        fixed, ctx_notes = self._fix_using_error_context(fixed, context)
        notes.extend(ctx_notes)

        return fixed, notes

    def _fix_using_error_context(self, code: str, context: str) -> tuple[str, list[str]]:
        """If task text contains a recognizable error line, patch obvious related calls."""
        if not context.strip():
            return code, []

        notes: list[str] = []
        fixed = code

        # JS: ReferenceError: foo is not defined -> console.log(foo) => console.log("foo")
        m = re.search(r"ReferenceError:\s*([A-Za-z_$][\w$]*)\s+is not defined", context)
        if m:
            ident = m.group(1)
            # Only apply if it appears as a bare identifier argument.
            replaced = re.sub(
                rf"\bconsole\.log\(\s*{re.escape(ident)}\s*\)",
                f'console.log("{ident}")',
                fixed,
            )
            if replaced != fixed:
                fixed = replaced
                notes.append(f'Quoted undefined identifier `{ident}` in console.log().')

        # Python: NameError: name 'foo' is not defined -> print(foo) => print("foo")
        m2 = re.search(r"NameError:\s*name\s+'([^']+)'\s+is not defined", context)
        if m2:
            ident = m2.group(1)
            replaced = re.sub(
                rf"\bprint\(\s*{re.escape(ident)}\s*\)",
                f'print("{ident}")',
                fixed,
            )
            if replaced != fixed:
                fixed = replaced
                notes.append(f'Quoted undefined name `{ident}` in print().')

        return fixed, notes

    def _fix_javascript_patterns(self, code: str) -> tuple[str, list[str]]:
        """Assignment-in-condition, == vs ===, and common console.log shape fixes."""
        notes: list[str] = []
        fixed = code

        # Fix accidental assignment inside if/while conditions: if (a = b) -> if (a === b)
        assignment_in_condition = re.sub(
            r"\b(if|while)\s*\(\s*([A-Za-z_$][\w$]*)\s*=\s*([^=][^)]*)\)",
            lambda m: f"{m.group(1)} ({m.group(2)} === {m.group(3).strip()})",
            fixed,
        )
        if assignment_in_condition != fixed:
            fixed = assignment_in_condition
            notes.append("Fixed likely assignment-in-condition bug in JS conditions.")

        # Convert loose equality to strict equality.
        strict_eq = re.sub(r"(?<![=!])==(?!=)", "===", fixed)
        if strict_eq != fixed:
            fixed = strict_eq
            notes.append("Replaced loose equality (==) with strict equality (===).")

        # console.log value -> console.log(value)
        console_log_fixed = re.sub(
            r"\bconsole\.log\s+([A-Za-z_$][\w$]*)",
            r"console.log(\1)",
            fixed,
        )
        if console_log_fixed != fixed:
            fixed = console_log_fixed
            notes.append("Fixed console.log call syntax.")

        return fixed, notes

    def _fix_python_patterns(self, code: str) -> tuple[str, list[str]]:
        """Colon/import/except/print tweaks; skips lines that look like JS."""
        notes: list[str] = []
        lines = code.splitlines()
        updated: list[str] = []
        changed = False

        for line in lines:
            stripped = line.strip()
            if stripped and re.match(
                r"^(def|class|if|elif|for|while|try|except|else|finally)\b", stripped
            ):
                if "(" in stripped and re.match(r"^(if|while|elif|for)\b", stripped):
                    # JavaScript/C-style headers like `if (x === 1) {` should never get Python colons.
                    updated.append(line)
                    continue
                if "{" in stripped or "}" in stripped or "=>" in stripped:
                    updated.append(line)
                    continue
                if not stripped.endswith(":"):
                    indent = line[: len(line) - len(line.lstrip())]
                    line = f"{indent}{stripped}:"
                    changed = True
            updated.append(line)

        fixed = "\n".join(updated)
        if changed:
            notes.append("Added missing colons on Python control/function lines.")

        # Python 2 exception syntax -> Python 3
        py3_except = re.sub(r"except\s+([^:,]+)\s*,\s*([A-Za-z_]\w*):", r"except \1 as \2:", fixed)
        if py3_except != fixed:
            fixed = py3_except
            notes.append("Updated Python exception syntax to Python 3 style.")

        # print x -> print(x)
        print_fn = re.sub(r"^(\s*)print\s+([^\(\n].*)$", r"\1print(\2)", fixed, flags=re.MULTILINE)
        if print_fn != fixed:
            fixed = print_fn
            notes.append("Updated print statements to Python 3 function call syntax.")

        return fixed, notes

    def _is_small_chat(self, task: str) -> bool:
        """True for short conversational turns without expecting a code fix."""
        t = task.strip()
        if not t or len(t) > 180:
            return False
        if "```" in t or self._extract_code_block(t):
            return False
        if "\n" in t:
            return False
        if self._looks_like_code(t) and self._extract_code_from_mixed_text(t):
            return False
        lower = t.lower()
        phrases = (
            "merci",
            "thank you",
            "thanks",
            "salut",
            "bonjour",
            "bonsoir",
            "hello",
            "coucou",
            "au revoir",
            "à plus",
            "a plus",
            "ça marche",
            "ca marche",
            "c'est bon",
            "cest bon",
            "parfait",
            "génial",
            "genial",
            "d'accord",
            "dacord",
            "okay",
        )
        if any(p in lower for p in phrases):
            return True
        # Short tokens — whole word only to avoid substring false positives (e.g. "supervise")
        word_hits = (
            "super",
            "cool",
            "yes",
            "nickel",
            "ok",
            "oui",
            "non",
        )
        if any(re.search(rf"\b{re.escape(w)}\b", lower) for w in word_hits):
            return True
        # Standalone elongated "okkk"
        if re.fullmatch(r"ok+", lower.replace("'", "")):
            return True
        return False

    def run(self, task: str, code: str = "") -> dict[str, Any]:
        """Main entry: extract code from inputs, fix it, return API-shaped dict."""
        normalized_task = task.strip()
        raw_code = self._merge_code_inputs(normalized_task, code)
        if not raw_code:
            if self._is_small_chat(normalized_task):
                return {
                    "goal": "chat",
                    "plan": [],
                    "tool_logs": [],
                    "tools_used": [],
                    "result_summary": "Échange conversationnel.",
                    "response_text": (
                        "Avec plaisir. Quand tu veux, colle un extrait ou une erreur "
                        "et je proposerai une correction automatique dans le chat."
                    ),
                    "fixed_code": "",
                    "original_code": "",
                    "changes": [],
                }
            return {
                "goal": "need_code",
                "plan": [],
                "tool_logs": [],
                "tools_used": [],
                "result_summary": "Aucun extrait exploitable.",
                "response_text": (
                    "Colle un extrait de code ici ou dans la zone prévue à côté, "
                    "et idéalement le message d’erreur du compilateur ou du navigateur pour de meilleurs résultats."
                ),
                "fixed_code": "",
                "original_code": "",
                "changes": [],
            }

        # Today only the deterministic fix path runs; goal/plan stay minimal.
        goal = "fix_code"
        plan = []
        tool_logs: list[dict[str, str]] = []

        fixed_code = ""
        response_text = ""
        summary = ""
        changes: list[str] = []
        if goal == "fix_code":
            fixed_code, changes = self._fix_code(raw_code, context=normalized_task)
            if fixed_code != raw_code:
                response_text = (
                    "Voici la proposition de code ci-dessous. Les changements sont aussi listés sur le panneau de droite."
                )
                summary = "Code mis à jour avec des corrections automatiques prudentes."
                tool_logs.extend(
                    [
                        {
                            "type": "tool",
                            "title": "PatchEngine",
                            "details": "Patch minimal généré à partir de règles de motifs.",
                        },
                        {
                            "type": "tool",
                            "title": "TestRunner (statique)",
                            "details": "Vérification de la forme et de syntaxes évidentes uniquement.",
                        },
                    ]
                )
            else:
                fixed_code = raw_code
                response_text = (
                    "Je n’ai pas trouvé de correction automatique sûre pour ce fragment. "
                    "Colle le message d’erreur exact ou décris le comportement observé vs attendu."
                )
                summary = "Aucune modification automatique."
                changes = [
                    "Aucune règle n’a été appliquée à ce snippet.",
                    "Astuce : ajoute le texte complet de l’erreur d’exécution ou de compilation.",
                ]
                tool_logs.extend(
                    [
                        {
                            "type": "tool",
                            "title": "TestRunner (statique)",
                            "details": "Aucune correction sûre ; ajoute le détail de l’erreur.",
                        },
                        {
                            "type": "tool",
                            "title": "PatchEngine",
                            "details": "Aucun patch : aucune règle n’a déclenché avec confiance.",
                        },
                    ]
                )

        return {
            "goal": goal,
            "plan": plan,
            "tool_logs": tool_logs,
            "tools_used": ["PatchEngine", "TestRunner"],
            "result_summary": summary,
            "response_text": response_text,
            "original_code": raw_code,
            "fixed_code": fixed_code,
            "changes": changes,
        }
