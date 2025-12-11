import { useEffect, useState } from 'react'
import { ChatView } from '@/components/ChatView'
import { MeetingView } from '@/components/MeetingView'
import { SettingsView } from '@/components/SettingsView'
import { SlackView } from '@/components/SlackView'
import { 
  MessageSquare, 
  FileText, 
  Settings, 
  Bot,
  Slack as SlackIcon,
  Moon,
  Sun,
} from 'lucide-react'

function App() {
  const [activeTab, setActiveTab] = useState<'chat' | 'meeting' | 'slack' | 'settings'>('chat')
  const [theme, setTheme] = useState<'light' | 'dark'>('light')

  useEffect(() => {
    if (typeof window === 'undefined') return

    const stored = (window.localStorage.getItem('theme') as 'light' | 'dark' | null) || null
    const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches
    const initial = stored || (prefersDark ? 'dark' : 'light')

    setTheme(initial)
    if (initial === 'dark') {
      document.documentElement.classList.add('dark')
    } else {
      document.documentElement.classList.remove('dark')
    }
  }, [])

  const toggleTheme = () => {
    if (typeof window === 'undefined') return
    setTheme((prev) => {
      const next: 'light' | 'dark' = prev === 'light' ? 'dark' : 'light'
      if (next === 'dark') {
        document.documentElement.classList.add('dark')
      } else {
        document.documentElement.classList.remove('dark')
      }
      window.localStorage.setItem('theme', next)
      return next
    })
  }

  const navItems = [
    { id: 'chat', label: 'Chat', icon: MessageSquare },
    { id: 'meeting', label: 'Meetings', icon: FileText },
    { id: 'slack', label: 'Slack', icon: SlackIcon },
    { id: 'settings', label: 'Settings', icon: Settings },
  ]

  return (
    <div className="h-screen flex flex-col bg-background text-foreground overflow-hidden">
      {/* Top Header with navigation on the right */}
      <header className="h-14 border-b bg-card flex items-center justify-between px-4 flex-shrink-0">
        {/* Left: Logo and title */}
        <div className="flex items-center gap-3">
          <Bot className="h-7 w-7 text-primary" />
          <div>
            <h1 className="text-sm font-semibold leading-tight">AI Workforce Assistant</h1>
            <p className="text-[10px] text-muted-foreground">Multi-Agent System</p>
          </div>
        </div>

        {/* Right: Navigation tabs + theme toggle */}
        <div className="flex items-center gap-1">
          {navItems.map((item) => {
            const Icon = item.icon
            const isActive = activeTab === item.id
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveTab(item.id as typeof activeTab)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm transition-colors ${
                  isActive
                    ? 'bg-primary text-primary-foreground'
                    : 'hover:bg-muted text-muted-foreground hover:text-foreground'
                }`}
              >
                <Icon className="h-4 w-4" />
                <span className="hidden sm:inline">{item.label}</span>
              </button>
            )
          })}
          <div className="w-px h-6 bg-border mx-2" />
          <button
            type="button"
            onClick={toggleTheme}
            className="inline-flex items-center gap-1 rounded-md border px-2 py-1.5 text-xs hover:bg-muted"
            title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          >
            {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
      </header>

      {/* Main content area - takes remaining height. We keep all views mounted and
          only toggle visibility so each tab preserves its internal state when
          you switch away and come back. */}
      <main className="flex-1 min-h-0 overflow-hidden">
        <div className={activeTab === 'chat' ? 'h-full' : 'h-full hidden'}>
          <ChatView />
        </div>
        <div className={activeTab === 'meeting' ? 'h-full' : 'h-full hidden'}>
          <MeetingView />
        </div>
        <div className={activeTab === 'slack' ? 'h-full' : 'h-full hidden'}>
          <SlackView />
        </div>
        <div className={activeTab === 'settings' ? 'h-full' : 'h-full hidden'}>
          <SettingsView />
        </div>
      </main>
    </div>
  )
}

export default App
