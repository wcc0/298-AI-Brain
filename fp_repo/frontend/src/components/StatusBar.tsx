import { useState, useEffect } from 'react'
import { Badge } from '@/components/ui/badge'
import { checkHealth, checkLLMHealth } from '@/lib/api'
import { Activity, Cpu } from 'lucide-react'

export function StatusBar() {
  const [apiStatus, setApiStatus] = useState<'loading' | 'ok' | 'error'>('loading')
  const [llmStatus, setLlmStatus] = useState<'loading' | 'ok' | 'error'>('loading')
  const [llmModel, setLlmModel] = useState<string>('')

  useEffect(() => {
    const checkStatuses = async () => {
      try {
        await checkHealth()
        setApiStatus('ok')
      } catch {
        setApiStatus('error')
      }

      try {
        const llmHealth = await checkLLMHealth()
        if (llmHealth.status === 'ok') {
          setLlmStatus('ok')
          setLlmModel(llmHealth.default_model)
        } else {
          setLlmStatus('error')
        }
      } catch {
        setLlmStatus('error')
      }
    }

    checkStatuses()
    const interval = setInterval(checkStatuses, 30000)
    return () => clearInterval(interval)
  }, [])

  return (
    <div className="flex items-center gap-3">
      <div className="flex items-center gap-2">
        <Activity className="h-4 w-4 text-muted-foreground" />
        <span className="text-sm text-muted-foreground">API:</span>
        <Badge variant={apiStatus === 'ok' ? 'success' : apiStatus === 'error' ? 'destructive' : 'secondary'}>
          {apiStatus}
        </Badge>
      </div>
      <div className="flex items-center gap-2">
        <Cpu className="h-4 w-4 text-muted-foreground" />
        <span className="text-sm text-muted-foreground">LLM:</span>
        <Badge variant={llmStatus === 'ok' ? 'success' : llmStatus === 'error' ? 'destructive' : 'secondary'}>
          {llmStatus === 'ok' && llmModel ? llmModel : llmStatus}
        </Badge>
      </div>
    </div>
  )
}
