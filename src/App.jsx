import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import './App.css'

const STREAM_URL = 'http://127.0.0.1:8000/api/agent/run/stream'

const STORAGE_MESSAGES = 'code-helper-messages-v1'
const STORAGE_THEME = 'code-helper-theme'
const STORAGE_ACCENT = 'code-helper-accent'

const DEFAULT_GREETING = {
  role: 'assistant',
  content:
    "Tu peux chatter sur tout sujet (IA optionnelle) ou corriger du code : si un extrait est détecté, la correction locale s’affiche ici aussi. Ajoute OPENAI_API_KEY au backend pour un LLM compatible OpenAI (option OPENAI_BASE_URL pour un endpoint local).",
}

/** Builds API turns from UI messages (bundles corrected code blocks into assistant text). */
function toConversationApiPayload(history) {
  const out = []
  for (const m of history) {
    if (!m || (m.role !== 'user' && m.role !== 'assistant')) continue
    let text = typeof m.content === 'string' ? m.content.trim() : ''
    const extra = typeof m.code === 'string' ? m.code.trim() : ''
    if (m.role === 'assistant' && extra) {
      const fence = `\n\n\`\`\`\n${extra}\n\`\`\``
      text = text ? `${text}${fence}` : `\`\`\`\n${extra}\n\`\`\``
    }
    const c = text.trim().slice(0, 47_000)
    if (!c.length) continue
    out.push({ role: m.role, content: c })
  }
  return out
}

const QUICK_EXAMPLES = [
  {
    label: 'Python — print (ancienne syntaxe)',
    task: '',
    code: 'print hello',
  },
  {
    label: 'JS — if et console.log',
    task: '',
    code: 'if (x = 5) {\n  console.log hello\n}',
  },
  {
    label: 'JS + erreur (ReferenceError)',
    task: 'ReferenceError: hello is not defined',
    code: 'console.log(hello)',
  },
  {
    label: 'Python — except ancien style',
    task: '',
    code: 'try:\n  x = 1\nexcept Exception, e:\n  print e',
  },
]

function loadStoredMessages() {
  try {
    const raw = localStorage.getItem(STORAGE_MESSAGES)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed) || parsed.length === 0) return null
    return parsed.filter(
      (m) =>
        m &&
        (m.role === 'user' || m.role === 'assistant') &&
        typeof m.content === 'string' &&
        (m.code === undefined || typeof m.code === 'string'),
    )
  } catch {
    return null
  }
}

function App() {
  const [taskInput, setTaskInput] = useState('')
  const [codeInput, setCodeInput] = useState('')
  const [originalCode, setOriginalCode] = useState('')
  const [messages, setMessages] = useState(() => loadStoredMessages() ?? [DEFAULT_GREETING])
  const [toolLogs, setToolLogs] = useState([])
  const [changes, setChanges] = useState([])
  const [fixedCode, setFixedCode] = useState('')
  const [memory, setMemory] = useState([])
  const [running, setRunning] = useState(false)
  const [theme, setTheme] = useState(() => localStorage.getItem(STORAGE_THEME) || 'light')
  const [accent, setAccent] = useState(() => localStorage.getItem(STORAGE_ACCENT) || 'violet')
  const [apiReachable, setApiReachable] = useState(null)
  const [llmConfigured, setLlmConfigured] = useState(null)
  const [toast, setToast] = useState(null)

  const chatLogRef = useRef(null)
  const fileInputRef = useRef(null)

  const canSend = (taskInput.trim().length > 0 || codeInput.trim().length > 0) && !running

  const stats = useMemo(
    () => ({
      tasksCompleted: memory.length,
      toolExecutions: toolLogs.length,
      codeFixes: memory.filter((item) => item.goal === 'fix_code').length,
    }),
    [memory, toolLogs.length],
  )

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem(STORAGE_THEME, theme)
  }, [theme])

  useEffect(() => {
    document.documentElement.dataset.accent = accent
    localStorage.setItem(STORAGE_ACCENT, accent)
  }, [accent])

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_MESSAGES, JSON.stringify(messages))
    } catch {
      /* ignore quota */
    }
  }, [messages])

  useEffect(() => {
    const el = chatLogRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages, running])

  useEffect(() => {
    let cancelled = false
    async function ping() {
      try {
        const r = await fetch('http://127.0.0.1:8000/health')
        if (cancelled) return
        setApiReachable(r.ok)
        if (r.ok) {
          try {
            const j = await r.json()
            setLlmConfigured(Boolean(j.llm_configured))
          } catch {
            setLlmConfigured(null)
          }
        } else setLlmConfigured(null)
      } catch {
        if (!cancelled) setApiReachable(false)
      }
    }
    ping()
    const id = setInterval(ping, 25000)
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [])

  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), 2000)
    return () => clearTimeout(t)
  }, [toast])

  const appendMessage = useCallback((role, content) => {
    setMessages((prev) => [...prev, { role, content }])
  }, [])

  const copyText = async (text) => {
    try {
      await navigator.clipboard.writeText(text)
      setToast('Copié dans le presse-papiers.')
    } catch {
      /* ignore */
    }
  }

  const clearHistory = () => {
    setMessages([DEFAULT_GREETING])
    try {
      localStorage.removeItem(STORAGE_MESSAGES)
    } catch {
      /* ignore */
    }
  }

  const applyExample = (ex) => {
    setTaskInput(ex.task)
    setCodeInput(ex.code)
  }

  const onFileSelected = (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => {
      const text = typeof reader.result === 'string' ? reader.result : ''
      setCodeInput((prev) => (prev ? `${prev}\n\n${text}` : text))
    }
    reader.readAsText(file)
    event.target.value = ''
  }

  const runAgent = async (taskSnapshot, codeSnapshot, priorTurnsForApi, memoryHint) => {
    const utterance = taskSnapshot.trim()
    const hasCodeField = Boolean(codeSnapshot.trim())
    setRunning(true)

    let assistantBuffer = ''
    setMessages((prev) => [...prev, { role: 'assistant', content: '' }])

    try {
      const response = await fetch(STREAM_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          task: utterance,
          code: codeSnapshot,
          messages: priorTurnsForApi,
        }),
      })

      if (!response.ok) {
        throw new Error('Python model is unavailable')
      }

      const reader = response.body?.getReader()
      if (!reader) throw new Error('No stream')

      const decoder = new TextDecoder()
      let carry = ''
      let payload = null

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        carry += decoder.decode(value, { stream: true })
        const lines = carry.split('\n')
        carry = lines.pop() ?? ''
        for (const line of lines) {
          if (!line.trim()) continue
          let obj
          try {
            obj = JSON.parse(line)
          } catch {
            continue
          }
          if (obj.type === 'text') {
            assistantBuffer += obj.content
            setMessages((prev) => {
              const next = [...prev]
              const last = next[next.length - 1]
              next[next.length - 1] = {
                ...last,
                role: 'assistant',
                content: assistantBuffer,
              }
              return next
            })
          }
          if (obj.type === 'complete') {
            payload = obj.payload
          }
        }
      }
      if (carry.trim()) {
        try {
          const obj = JSON.parse(carry)
          if (obj.type === 'complete') payload = obj.payload
        } catch {
          /* ignore incomplete trailing chunk */
        }
      }

      if (payload) {
        setToolLogs(payload.tool_logs ?? [])
        setChanges(payload.changes ?? [])
        setFixedCode(payload.fixed_code ?? '')
        setOriginalCode(payload.original_code ?? codeSnapshot.trim())

        const memoryLabel =
          memoryHint ||
          utterance ||
          (hasCodeField ? 'Correction (champ code)' : '(message)')

        const finalText = String(payload.response_text ?? '').trimEnd()
        const fixed = typeof payload.fixed_code === 'string' ? payload.fixed_code : ''
        const hasSolution = fixed.length > 0

        setMessages((prev) => {
          const next = [...prev]
          const idx = next.length - 1
          if (idx >= 0 && next[idx]?.role === 'assistant') {
            const mergedText = finalText || assistantBuffer.trimEnd() || next[idx].content
            next[idx] = {
              role: 'assistant',
              content: mergedText,
              ...(hasSolution ? { code: fixed } : {}),
            }
          }
          return next
        })

        setMemory((prev) => [
          {
            task: memoryLabel.slice(0, 400),
            goal: payload.goal ?? 'analyze',
            tools: payload.tools_used ?? [],
            timestamp: new Date().toLocaleTimeString(),
          },
          ...prev,
        ])
      }
    } catch {
      setMessages((prev) => {
        const next = [...prev]
        next[next.length - 1] = {
          role: 'assistant',
          content: 'Backend Python injoignable. Lance : python backend/server.py',
        }
        return next
      })
    } finally {
      setRunning(false)
      fetch('http://127.0.0.1:8000/health')
        .then(async (r) => {
          setApiReachable(r.ok)
          if (r.ok) {
            try {
              const j = await r.json()
              setLlmConfigured(Boolean(j.llm_configured))
            } catch {
              /* ignore */
            }
          }
        })
        .catch(() => setApiReachable(false))
    }
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    const task = taskInput.trim()
    const code = codeInput.trim()
    if ((!task && !code) || running) return

    const userBubble = task || 'Corrige ce code.'
    const priorSnapshot = messages
    const conversationPayload = toConversationApiPayload(priorSnapshot).slice(-40)
    appendMessage('user', userBubble)

    const taskSnapshot = task
    const codeSnapshot = code
    setTaskInput('')

    await runAgent(taskSnapshot, codeSnapshot, conversationPayload, userBubble)
  }

  const lastIndex = messages.length - 1
  const streamingAssistant =
    running && lastIndex >= 0 && messages[lastIndex]?.role === 'assistant'

  return (
    <main className="agent-layout">
      {toast ? (
        <div className="toast" role="status">
          {toast}
        </div>
      ) : null}
      <div className="agent-shell">
      <header className="hero-card">
        <div className="hero-top">
          <div className="hero-brand">
            <p className="tag">Agent autonome — Code Helper</p>
            <div
              className="api-pill"
              data-state={
                apiReachable === null ? 'unknown' : apiReachable ? 'ok' : 'off'
              }
              title={
                apiReachable === false
                  ? 'Backend injoignable — lance python backend/server.py'
                  : 'API locale (port 8000)'
              }
            >
              <span className="api-dot" aria-hidden />
              API {apiReachable === false ? 'hors ligne' : apiReachable ? 'OK' : '…'}
            </div>
            <div
              className={`api-pill llm-pill ${
                llmConfigured === true ? '' : llmConfigured === false ? 'is-off' : 'is-unknown'
              }`}
              title={
                llmConfigured === false
                  ? 'Définis OPENAI_API_KEY sur le backend pour chatter avec un LLM.'
                  : 'Chat IA prêt — OPENAI_CHAT_MODEL (défaut gpt-4o-mini), OPENAI_BASE_URL pour un backend compatible.'
              }
            >
              <span className="api-dot llm-dot" aria-hidden />
              IA{' '}
              {llmConfigured === false ? 'off' : llmConfigured ? 'activée' : '…'}
            </div>
          </div>
          <div className="hero-controls">
            <label className="control">
              <span>Thème</span>
              <select
                value={theme}
                onChange={(e) => setTheme(e.target.value)}
                aria-label="Thème clair ou sombre"
              >
                <option value="light">Clair</option>
                <option value="dark">Sombre</option>
              </select>
            </label>
            <label className="control">
              <span>Couleur</span>
              <select
                value={accent}
                onChange={(e) => setAccent(e.target.value)}
                aria-label="Accent visuel"
              >
                <option value="violet">Violet</option>
                <option value="teal">Turquoise</option>
                <option value="coral">Corail</option>
              </select>
            </label>
            <button type="button" className="ghost" onClick={clearHistory}>
              Effacer l&apos;historique
            </button>
          </div>
        </div>
        <div className="hero-title-row">
          <h1>Code Helper</h1>
        </div>
        <p className="hero-desc">
          <strong>Code</strong> : correction automatique par règles locales dès que du snippet est vu.{' '}
          <strong>Conversation</strong> : messages généraux si{' '}
          <code>OpenAI-compatible</code> est configuré côté serveur (<code>OPENAI_API_KEY</code>, option{' '}
          <code>OPENAI_BASE_URL</code>). Historique <strong>dans ton navigateur</strong>, tout en flux.
        </p>
      </header>

      <section className="workspace">
        <article className="chat-panel">
          <div
            className="chat-toolbar"
            role="region"
            aria-label="Résumé de la conversation"
          >
            <span className="chat-toolbar-label">Conversation</span>
            <span className="chat-toolbar-meta">{messages.length} message(s)</span>
            <span className="chat-toolbar-hint">
              {llmConfigured === false
                ? 'IA hors ligne — OPENAI_API_KEY'
                : 'Multitours (historique envoyé au serveur)'}
            </span>
          </div>
          <div
            className="chat-log"
            ref={chatLogRef}
            aria-busy={running}
            aria-live="polite"
          >
            {messages.map((message, index) => (
              <div
                key={`${message.role}-${index}`}
                className={`bubble ${message.role}${
                  streamingAssistant && index === lastIndex ? ' is-streaming' : ''
                }`}
              >
                <span>{message.role === 'assistant' ? 'Agent' : 'Toi'}</span>
                <div className="bubble-body-wrap">
                  <p className="bubble-body">
                    {message.content ||
                      (message.role === 'assistant' && streamingAssistant && index === lastIndex ? (
                        <span className="typing-dots" aria-hidden>
                          <span />
                          <span />
                          <span />
                        </span>
                      ) : (
                        ''
                      ))}
                    {streamingAssistant && index === lastIndex && message.content ? (
                      <span className="stream-caret" aria-hidden />
                    ) : null}
                  </p>
                  {message.role === 'assistant' && message.code ? (
                    <div className="bubble-solution" aria-label="Code corrigé">
                      <div className="bubble-solution-toolbar">
                        <span className="bubble-solution-label">Code corrigé</span>
                        <button
                          type="button"
                          className="ghost ghost-compact"
                          onClick={() => copyText(message.code)}
                        >
                          Copier tout
                        </button>
                      </div>
                      <pre className="bubble-code" tabIndex={0}>
                        <code>{message.code}</code>
                      </pre>
                    </div>
                  ) : null}
                </div>
              </div>
            ))}
            {running ? (
              <p className="status status-pulse">
                <span className="status-icon" aria-hidden />
                Génération de la réponse (flux)…
              </p>
            ) : null}
          </div>

          <div className="quick-examples">
            <span className="quick-label">Exemples (un clic)</span>
            <div className="chips">
              {QUICK_EXAMPLES.map((ex) => (
                <button key={ex.label} type="button" className="chip" onClick={() => applyExample(ex)}>
                  {ex.label}
                </button>
              ))}
            </div>
          </div>

          <form className="composer" onSubmit={handleSubmit}>
            <label className="field">
              <span className="field-label">Message ou erreur</span>
              <input
                value={taskInput}
                onChange={(event) => setTaskInput(event.target.value)}
                placeholder="Question ou petite discussion, erreur compilateur, consigne pour le snippet…"
                autoComplete="off"
                aria-label="Message ou erreur"
              />
            </label>
            <label className="field">
              <span className="field-label">Code à corriger</span>
              <textarea
                value={codeInput}
                onChange={(event) => setCodeInput(event.target.value)}
                placeholder="Colle ou importe (.py, .js, .ts…); optionnel si tout est dans le message ci-dessus."
                aria-label="Code"
                rows={6}
              />
            </label>
            <div className="composer-actions">
              <input
                ref={fileInputRef}
                type="file"
                className="sr-only"
                accept=".py,.js,.ts,.jsx,.tsx,.txt,.json,.css,.html,.md,.csv"
                aria-label="Importer un fichier"
                onChange={onFileSelected}
              />
              <button type="button" className="secondary" onClick={() => fileInputRef.current?.click()}>
                Importer un fichier
              </button>
              <button type="submit" className="btn-primary" disabled={!canSend}>
                Envoyer →
              </button>
            </div>
          </form>
        </article>

        <aside className="side-panel">
          <section className="panel-block panel-block-accent">
            <div className="panel-head">
              <h2>Activité (outils)</h2>
              <p className="panel-sub">
                Étapes rapportées après la dernière exécution.
              </p>
            </div>
            <ul className="tool-list">
              {toolLogs.length === 0 ? (
                <li className="empty-hint">
                  Envoie un message ou du code : corrections locales (PatchEngine) ou réponse IA selon le cas.
                </li>
              ) : (
                toolLogs.slice(0, 8).map((entry, index) => (
                  <li key={`${entry.title}-${index}`} className="tool-item">
                    <strong>{entry.title}</strong>
                    <span>{entry.details}</span>
                  </li>
                ))
              )}
            </ul>
          </section>

          <section className="panel-block">
            <div className="panel-head">
              <h2>Avant / après</h2>
              <p className="panel-sub">Comparaison côte à côte du dernier résultat.</p>
            </div>
            {originalCode && fixedCode && originalCode === fixedCode ? (
              <p className="hint">Aucune modification automatique (sortie = entrée).</p>
            ) : null}
            <div className="code-grid">
              <div>
                <div className="code-header">
                  <span>Original</span>
                  {originalCode ? (
                    <button type="button" className="ghost" onClick={() => copyText(originalCode)}>
                      Copier
                    </button>
                  ) : null}
                </div>
                {originalCode ? (
                  <pre className="code-result" tabIndex={0}>
                    <code>{originalCode}</code>
                  </pre>
                ) : (
                  <p className="empty-hint">Colle du code et envoie.</p>
                )}
              </div>
              <div>
                <div className="code-header">
                  <span>Corrigé</span>
                  {fixedCode ? (
                    <button type="button" className="ghost" onClick={() => copyText(fixedCode)}>
                      Copier
                    </button>
                  ) : null}
                </div>
                {fixedCode ? (
                  <pre className="code-result code-result-fixed" tabIndex={0}>
                    <code>{fixedCode}</code>
                  </pre>
                ) : (
                  <p className="empty-hint">Pas encore de sortie.</p>
                )}
              </div>
            </div>
          </section>

          <section className="panel-block">
            <div className="panel-head">
              <h2>Modifications</h2>
              <p className="panel-sub">Journal des corrections automatiques.</p>
            </div>
            <ul className="change-list">
              {changes.length > 0 ? (
                changes.map((item) => (
                  <li key={item} className="change-item">
                    {item}
                  </li>
                ))
              ) : (
                <li className="empty-hint">
                  Aucune pour l&apos;instant — essaie un exemple ci-dessus.
                </li>
              )}
            </ul>
          </section>

          <section className="panel-block">
            <div className="panel-head">
              <h2>Mémoire</h2>
              <p className="panel-sub">Résumé local des dernières requêtes.</p>
            </div>
            <ul className="memory-list">
              {memory.length === 0 ? (
                <li className="empty-hint">Pas encore de session enregistrée.</li>
              ) : (
                memory.slice(0, 4).map((item) => (
                  <li key={`${item.timestamp}-${item.task}`} className="memory-item">
                    <span className={`goal-badge goal-badge--${item.goal}`}>
                      {item.goal.replace(/_/g, ' ')}
                    </span>
                    <span className="memory-task">{item.task}</span>
                    <span className="memory-time">{item.timestamp}</span>
                  </li>
                ))
              )}
            </ul>
          </section>

          <section className="panel-block stats-panel">
            <div className="panel-head">
              <h2>Stats</h2>
            </div>
            <div className="stat-grid">
              <div className="stat-chip">
                <span className="stat-value">{stats.tasksCompleted}</span>
                <span className="stat-label">Runs</span>
              </div>
              <div className="stat-chip">
                <span className="stat-value">{stats.toolExecutions}</span>
                <span className="stat-label">Logs outils</span>
              </div>
              <div className="stat-chip">
                <span className="stat-value">{stats.codeFixes}</span>
                <span className="stat-label">Corrections</span>
              </div>
            </div>
          </section>
        </aside>
      </section>
      </div>
    </main>
  )
}

export default App
