import { useState, useEffect } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { getAgentCapabilities } from '@/lib/api'
import { 
  Slack, 
  Check, 
  X, 
  RefreshCw,
  Database,
  Bot,
  Loader2,
  Settings,
  Activity,
  Cpu,
  Server,
  Wrench,
} from 'lucide-react'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

interface SlackStatus {
  status: string
  workspace?: string
  bot_user?: string
  bot_id?: string
  has_bot_token?: boolean
  message?: string
  error?: string
}

interface HealthStatus {
  status: string
  services: {
    llm: { status: string; available_models?: string[]; missing_models?: string[] }
    embeddings: { status: string; model?: string }
    database: { status: string; pgvector_installed?: boolean }
    slack: SlackStatus
  }
}

interface AppSettings {
  default_model?: string
  slack_configured?: boolean
}

interface AgentCapability {
  key: string
  name: string
  description: string
  status: string
  channels: string[]
  dependencies: string[]
  model?: string
  ready_for_frontend: boolean
}

interface OllamaModel {
  name: string
  available: boolean
}

export function SettingsView() {
  const [slackStatus, setSlackStatus] = useState<SlackStatus | null>(null)
  const [healthStatus, setHealthStatus] = useState<HealthStatus | null>(null)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [appSettings, setAppSettings] = useState<AppSettings | null>(null)
  const [defaultModel, setDefaultModel] = useState('')
  const [isSavingSettings, setIsSavingSettings] = useState(false)
  const [apiStatus, setApiStatus] = useState<'loading' | 'ok' | 'error'>('loading')
  const [llmStatus, setLlmStatus] = useState<'loading' | 'ok' | 'error'>('loading')
  const [llmModel, setLlmModel] = useState<string>('')
  const [ollamaModels, setOllamaModels] = useState<OllamaModel[]>([])
  const [isCheckingOllama, setIsCheckingOllama] = useState(false)
  const [agentCapabilities, setAgentCapabilities] = useState<AgentCapability[]>([])

  useEffect(() => {
    fetchStatus()
    checkApiAndLlm()
    checkOllamaModels()
    fetchAgentCapabilities()
  }, [])

  const fetchAgentCapabilities = async () => {
    try {
      const data = await getAgentCapabilities()
      setAgentCapabilities(data.capabilities || [])
    } catch (error) {
      console.error('Failed to fetch agent capabilities:', error)
    }
  }

  const fetchStatus = async () => {
    setIsRefreshing(true)
    try {
      const [slackRes, healthRes, settingsRes] = await Promise.all([
        fetch(`${API_BASE}/api/slack/status`),
        fetch(`${API_BASE}/health`),
        fetch(`${API_BASE}/api/settings`),
      ])
      
      if (slackRes.ok) {
        setSlackStatus(await slackRes.json())
      }
      if (healthRes.ok) {
        setHealthStatus(await healthRes.json())
      }

      if (settingsRes.ok) {
        const data = await settingsRes.json()
        setAppSettings(data)
        if (typeof data.default_model === 'string') {
          setDefaultModel(data.default_model)
        } else {
          setDefaultModel('gpt-5-nano')
        }
      }
    } catch (error) {
      console.error('Failed to fetch status:', error)
    } finally {
      setIsRefreshing(false)
    }
  }

  const checkApiAndLlm = async () => {
    // Check API health
    try {
      const resp = await fetch(`${API_BASE}/health`)
      if (resp.ok) {
        setApiStatus('ok')
      } else {
        setApiStatus('error')
      }
    } catch {
      setApiStatus('error')
    }

    // Check LLM health
    try {
      const resp = await fetch(`${API_BASE}/llm/health`)
      if (resp.ok) {
        const data = await resp.json()
        if (data.status === 'ok') {
          setLlmStatus('ok')
          setLlmModel(data.default_model || '')
        } else {
          setLlmStatus('error')
        }
      } else {
        setLlmStatus('error')
      }
    } catch {
      setLlmStatus('error')
    }
  }

  const checkOllamaModels = async () => {
    setIsCheckingOllama(true)
    try {
      const resp = await fetch(`${API_BASE}/api/ollama/health`)
      if (resp.ok) {
        const data = await resp.json()
        if (data.models && Array.isArray(data.models)) {
          setOllamaModels(data.models.map((m: { name: string; available: boolean }) => ({
            name: m.name,
            available: m.available
          })))
        }
      } else {
        // Fallback: mark both as unavailable
        setOllamaModels([
          { name: 'gemma3n-summarizer:latest', available: false },
          { name: 'gemma3n-action-items:latest', available: false }
        ])
      }
    } catch {
      setOllamaModels([
        { name: 'gemma3n-summarizer:latest', available: false },
        { name: 'gemma3n-action-items:latest', available: false }
      ])
    } finally {
      setIsCheckingOllama(false)
    }
  }

  const saveModelConfig = async () => {
    setIsSavingSettings(true)
    try {
      const resp = await fetch(`${API_BASE}/api/settings`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ default_model: defaultModel || undefined }),
      })
      if (resp.ok) {
        const data = await resp.json()
        if (data.settings) {
          setAppSettings(data.settings)
        }
      }
    } catch (error) {
      console.error('Failed to save settings:', error)
    } finally {
      setIsSavingSettings(false)
    }
  }

  const StatusBadge = ({ status }: { status: string }) => (
    <Badge variant={status === 'healthy' || status === 'connected' ? 'default' : 'destructive'}>
      {status === 'healthy' || status === 'connected' ? (
        <Check className="h-3 w-3 mr-1" />
      ) : (
        <X className="h-3 w-3 mr-1" />
      )}
      {status}
    </Badge>
  )

  return (
    <div className="h-full overflow-y-auto p-4">
      <div className="space-y-6 max-w-3xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold">Settings</h2>
          <p className="text-muted-foreground">Configure integrations and services</p>
        </div>
        <Button variant="outline" onClick={() => { fetchStatus(); checkApiAndLlm(); checkOllamaModels(); fetchAgentCapabilities(); }} disabled={isRefreshing}>
          <RefreshCw className={`h-4 w-4 mr-2 ${isRefreshing ? 'animate-spin' : ''}`} />
          Refresh
        </Button>
      </div>

      {/* API & LLM Status */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Activity className="h-5 w-5" />
            API & LLM Status
          </CardTitle>
          <CardDescription>Real-time health checks for backend services</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* API Status */}
          <div className="flex items-center justify-between p-3 border rounded-lg">
            <div className="flex items-center gap-3">
              <Server className="h-5 w-5" />
              <div>
                <p className="font-medium">Backend API</p>
                <p className="text-sm text-muted-foreground">FastAPI server connection</p>
              </div>
            </div>
            <Badge variant={apiStatus === 'ok' ? 'default' : apiStatus === 'error' ? 'destructive' : 'secondary'}>
              {apiStatus === 'ok' ? <Check className="h-3 w-3 mr-1" /> : apiStatus === 'error' ? <X className="h-3 w-3 mr-1" /> : null}
              {apiStatus}
            </Badge>
          </div>

          {/* LLM Status */}
          <div className="flex items-center justify-between p-3 border rounded-lg">
            <div className="flex items-center gap-3">
              <Cpu className="h-5 w-5" />
              <div>
                <p className="font-medium">LLM Service (Chat/Tools)</p>
                <p className="text-sm text-muted-foreground">
                  {llmModel ? `Model: ${llmModel}` : 'OpenAI-compatible API'}
                </p>
              </div>
            </div>
            <Badge variant={llmStatus === 'ok' ? 'default' : llmStatus === 'error' ? 'destructive' : 'secondary'}>
              {llmStatus === 'ok' ? <Check className="h-3 w-3 mr-1" /> : llmStatus === 'error' ? <X className="h-3 w-3 mr-1" /> : null}
              {llmStatus === 'ok' && llmModel ? llmModel : llmStatus}
            </Badge>
          </div>

          {/* Ollama Models for Meetings */}
          <div className="p-3 border rounded-lg space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <Bot className="h-5 w-5" />
                <div>
                  <p className="font-medium">Ollama Models (Meetings)</p>
                  <p className="text-sm text-muted-foreground">Local Gemma 3n models for summarization & action items</p>
                </div>
              </div>
              {isCheckingOllama && <Loader2 className="h-4 w-4 animate-spin" />}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {ollamaModels.length === 0 ? (
                <p className="text-xs text-muted-foreground col-span-2">Checking Ollama models...</p>
              ) : (
                ollamaModels.map((model) => (
                  <div key={model.name} className="flex items-center justify-between p-2 bg-muted rounded text-sm">
                    <span className="truncate">{model.name.replace(':latest', '')}</span>
                    <Badge variant={model.available ? 'default' : 'destructive'} className="text-xs">
                      {model.available ? 'Available' : 'Not found'}
                    </Badge>
                  </div>
                ))
              )}
            </div>
            {ollamaModels.some(m => !m.available) && (
              <p className="text-xs text-muted-foreground">
                Missing models? Run: <code className="px-1 bg-muted rounded">ollama pull gemma3n-summarizer</code>
              </p>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Central Agent Architecture */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Wrench className="h-5 w-5" />
            Central Agent Capabilities
          </CardTitle>
          <CardDescription>
            Frontend-facing capability registry for the single central agent architecture
          </CardDescription>
        </CardHeader>
        <CardContent>
          {agentCapabilities.length === 0 ? (
            <div className="text-sm text-muted-foreground">No capability metadata loaded yet.</div>
          ) : (
            <div className="space-y-3">
              {agentCapabilities.map((capability) => (
                <div key={capability.key} className="rounded-lg border p-3">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="font-medium">{capability.name}</p>
                      <p className="mt-1 text-sm text-muted-foreground">{capability.description}</p>
                    </div>
                    <Badge variant={capability.status === 'planned' ? 'secondary' : 'default'}>
                      {capability.status}
                    </Badge>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">
                    <span>Channels: {capability.channels.join(', ')}</span>
                    {capability.model ? <span>Model: {capability.model}</span> : null}
                    <span>Frontend ready: {capability.ready_for_frontend ? 'yes' : 'no'}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Slack Integration */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Slack className="h-5 w-5" />
            Slack Integration
          </CardTitle>
          <CardDescription>
            Connected via Bot Token - Full control from Chat tab
          </CardDescription>
        </CardHeader>
        <CardContent>
          {slackStatus?.status === 'connected' ? (
            <div className="space-y-4">
              <div className="flex items-center justify-between p-4 bg-green-50 dark:bg-green-950 rounded-lg">
                <div className="flex items-center gap-3">
                  <Check className="h-5 w-5 text-green-600" />
                  <div>
                    <p className="font-medium">Connected to {slackStatus.workspace}</p>
                    <p className="text-sm text-muted-foreground">
                      Bot: {slackStatus.bot_user}
                    </p>
                  </div>
                </div>
                <Badge variant="default">Active</Badge>
              </div>
              
              <div className="p-3 bg-blue-50 dark:bg-blue-950 rounded-lg">
                <p className="text-sm font-medium text-blue-800 dark:text-blue-200">
                  Available Slack Actions (via Chat tab):
                </p>
                <ul className="text-xs text-blue-600 dark:text-blue-400 mt-2 space-y-1">
                  <li>• Get all channels and their info</li>
                  <li>• Read and search messages</li>
                  <li>• Send messages to any channel</li>
                  <li>• Summarize channel conversations</li>
                  <li>• Add reactions to messages</li>
                  <li>• Get thread replies</li>
                  <li>• List workspace users</li>
                </ul>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center justify-between p-4 bg-muted rounded-lg">
                <div className="flex items-center gap-3">
                  <X className="h-5 w-5 text-muted-foreground" />
                  <div>
                    <p className="font-medium">Not connected</p>
                    <p className="text-sm text-muted-foreground">
                      Set SLACK_BOT_TOKEN in .env
                    </p>
                  </div>
                </div>
              </div>
              
              <div className="text-sm text-muted-foreground">
                <p className="font-medium mb-2">To set up Slack:</p>
                <ol className="list-decimal list-inside space-y-1">
                  <li>Create a Slack App at <a href="https://api.slack.com/apps" target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">api.slack.com/apps</a></li>
                  <li>Add Bot Token Scopes: channels:read, channels:history, chat:write, reactions:read, reactions:write, users:read</li>
                  <li>Install the app to your workspace</li>
                  <li>Copy the Bot User OAuth Token (starts with xoxb-)</li>
                  <li>Set <code className="px-1 bg-muted rounded">SLACK_BOT_TOKEN=xoxb-...</code> in .env</li>
                  <li>Restart the backend server</li>
                </ol>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* System Status */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Settings className="h-5 w-5" />
            System Status
          </CardTitle>
          <CardDescription>
            Health check of all backend services
          </CardDescription>
        </CardHeader>
        <CardContent>
          {healthStatus ? (
            <div className="space-y-4">
              {/* LLM Status */}
              <div className="flex items-center justify-between p-3 border rounded-lg">
                <div className="flex items-center gap-3">
                  <Bot className="h-5 w-5" />
                  <div>
                    <p className="font-medium">LLM Service (OpenAI GPT-5 nano)</p>
                    <p className="text-sm text-muted-foreground">
                      {healthStatus.services.llm.available_models?.length || 0} models available
                    </p>
                  </div>
                </div>
                <StatusBadge status={healthStatus.services.llm.status} />
              </div>
              
              {healthStatus.services.llm.missing_models && 
               healthStatus.services.llm.missing_models.length > 0 && (
                <div className="p-3 bg-yellow-50 dark:bg-yellow-950 rounded-lg text-sm">
                  <p className="font-medium text-yellow-800 dark:text-yellow-200">Missing models:</p>
                  <p className="text-yellow-700 dark:text-yellow-300">
                    {healthStatus.services.llm.missing_models.join(', ')}
                  </p>
                  <p className="mt-1 text-yellow-600 dark:text-yellow-400">
                    Run: python scripts/setup_ollama.py
                  </p>
                </div>
              )}

              {/* Database Status */}
              <div className="flex items-center justify-between p-3 border rounded-lg">
                <div className="flex items-center gap-3">
                  <Database className="h-5 w-5" />
                  <div>
                    <p className="font-medium">Database (PostgreSQL + pgvector)</p>
                    <p className="text-sm text-muted-foreground">
                      pgvector: {healthStatus.services.database.pgvector_installed ? 'installed' : 'not installed'}
                    </p>
                  </div>
                </div>
                <StatusBadge status={healthStatus.services.database.status} />
              </div>

              {/* Embeddings Status */}
              <div className="flex items-center justify-between p-3 border rounded-lg">
                <div className="flex items-center gap-3">
                  <Bot className="h-5 w-5" />
                  <div>
                    <p className="font-medium">Embeddings Service</p>
                    <p className="text-sm text-muted-foreground">
                      Model: {healthStatus.services.embeddings.model || 'not configured'}
                    </p>
                  </div>
                </div>
                <StatusBadge status={healthStatus.services.embeddings.status} />
              </div>
            </div>
          ) : (
            <div className="text-center py-8 text-muted-foreground">
              <Loader2 className="h-8 w-8 animate-spin mx-auto mb-2" />
              Loading status...
            </div>
          )}
        </CardContent>
      </Card>

      {/* Model Configuration */}
      <Card>
        <CardHeader>
          <CardTitle>Model Configuration</CardTitle>
          <CardDescription>
            Configure which models to use for each agent
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-4">
            <div className="p-3 bg-green-50 dark:bg-green-950 rounded-lg mb-4">
              <p className="text-sm font-medium text-green-800 dark:text-green-200">
                🚀 Gemma 3n Inference Models (Optimized for Low-Resource Systems)
              </p>
              <p className="text-xs text-green-600 dark:text-green-400 mt-1">
                Fine-tuned on AMI/ICSI + synthetic data. Runs efficiently on CPU/MPS/GPU.
              </p>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="text-sm font-medium">Summarizer Model</label>
                <Input value="models/inference/summarizer" disabled className="mt-1" />
              </div>
              <div>
                <label className="text-sm font-medium">Model Type</label>
                <Input value="Gemma 3n (Fine-tuned)" disabled className="mt-1" />
              </div>
              <div>
                <label className="text-sm font-medium">Action Items Model</label>
                <Input value="models/inference/action-items" disabled className="mt-1" />
              </div>
              <div>
                <label className="text-sm font-medium">Model Type</label>
                <Input value="Gemma 3n (Fine-tuned)" disabled className="mt-1" />
              </div>
              <div>
                <label className="text-sm font-medium">Chat/Tools (Orchestrator)</label>
                <Input value="OpenAI gpt-5-nano" disabled className="mt-1" />
              </div>
              <div>
                <label className="text-sm font-medium">Slack Integration</label>
                <Input value="gpt-5-nano + Slack API" disabled className="mt-1" />
              </div>
            </div>
            <p className="text-sm text-muted-foreground mt-4">
              Models are produced by the Colab notebook. Download and extract to <code className="px-1 bg-muted rounded">models/inference/</code>
            </p>
            <div className="mt-4 border-t pt-4 space-y-2">
              <p className="text-sm font-medium">Default Orchestrator Model (OpenAI)</p>
              <div className="flex gap-2">
                <Input
                  value={defaultModel}
                  onChange={(e) => setDefaultModel(e.target.value)}
                  placeholder="e.g. gpt-5-nano"
                  className="flex-1"
                />
                <Button
                  variant="outline"
                  onClick={saveModelConfig}
                  disabled={isSavingSettings}
                >
                  {isSavingSettings ? (
                    <Loader2 className="h-4 w-4 mr-1 animate-spin" />
                  ) : null}
                  Save
                </Button>
              </div>
              {appSettings?.default_model && (
                <p className="text-xs text-muted-foreground">
                  Stored in Supabase as: {appSettings.default_model}
                </p>
              )}
            </div>
          </div>
        </CardContent>
      </Card>
      </div>
    </div>
  )
}
