import { useState, useRef, useEffect } from 'react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Badge } from '@/components/ui/badge'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Input } from '@/components/ui/input'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { 
  Send, 
  Bot, 
  User, 
  Loader2, 
  Wrench, 
  Pencil, 
  Trash2, 
  PanelLeftClose, 
  PanelLeft, 
  Plus,
  MessageSquare,
  Calendar
} from 'lucide-react'

interface Message {
  role: 'user' | 'assistant'
  content: string
  toolCalls?: Array<{ tool: string; args: Record<string, unknown>; result?: unknown }>
  sources?: string[]
}

interface ChatResponse {
  response: string
  tool_calls: Array<{ tool: string; args: Record<string, unknown>; result: unknown }>
  sources: string[]
  conversation_id: string
}

interface ConversationSummary {
  id: string
  title: string
  createdAt: string
  updatedAt: string
  lastMessageSnippet: string
}

export function ChatView() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [editingConversationId, setEditingConversationId] = useState<string | null>(null)
  const [editingConversationTitle, setEditingConversationTitle] = useState('')
  const [chatSearchQuery, setChatSearchQuery] = useState('')
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const filteredConversations =
    chatSearchQuery.trim()
      ? conversations.filter((c) => {
          const q = chatSearchQuery.toLowerCase()
          return (
            c.title.toLowerCase().includes(q) ||
            (c.lastMessageSnippet || '').toLowerCase().includes(q)
          )
        })
      : conversations

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  // Load chat history from backend (Supabase via API) on mount
  useEffect(() => {
    const loadInitial = async () => {
      try {
        const response = await fetch('/api/chat/conversations')
        if (!response.ok) return
        const data = await response.json()
        if (Array.isArray(data)) {
          const convs = data as ConversationSummary[]
          setConversations(convs)
          if (convs.length > 0) {
            // Load the most recent conversation messages
            await selectConversation(convs[0].id)
          }
        }
      } catch (error) {
        console.error('Failed to load chat history from server:', error)
      }
    }
    loadInitial()
  }, [])

  const selectConversation = async (id: string) => {
    try {
      const response = await fetch(`/api/chat/conversations/${id}`)
      if (!response.ok) return
      const data = await response.json()
      const msgs: Message[] = (data || []).map((m: any) => ({
        role: m.role,
        content: m.content,
        toolCalls: m.toolCalls || [],
        sources: m.sources || [],
      }))
      setConversationId(id)
      setMessages(msgs)
    } catch (error) {
      console.error('Failed to switch conversation:', error)
    }
  }

  const newConversation = () => {
    const id = `conv_${Date.now()}`
    const nowIso = new Date().toISOString()
    setConversationId(id)
    setMessages([])
    setConversations((prev) => [
      {
        id,
        title: 'New chat',
        createdAt: nowIso,
        updatedAt: nowIso,
        lastMessageSnippet: '',
      },
      ...prev,
    ])
  }

  const startEditingConversation = (conv: ConversationSummary) => {
    setEditingConversationId(conv.id)
    setEditingConversationTitle(conv.title)
  }

  const saveConversationTitle = async () => {
    if (!editingConversationId || !editingConversationTitle.trim()) {
      setEditingConversationId(null)
      return
    }

    const newTitle = editingConversationTitle.trim()
    try {
      const response = await fetch(`/api/chat/conversations/${editingConversationId}/rename`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: newTitle }),
      })
      if (!response.ok) throw new Error('Failed to rename conversation')
      setConversations((prev) =>
        prev.map((c) => (c.id === editingConversationId ? { ...c, title: newTitle } : c)),
      )
    } catch (error) {
      console.error('Failed to rename conversation:', error)
    } finally {
      setEditingConversationId(null)
    }
  }

  const deleteConversation = async (id: string) => {
    if (!window.confirm('Delete this conversation?')) return
    try {
      const response = await fetch(`/api/chat/${id}`, { method: 'DELETE' })
      if (!response.ok) throw new Error('Failed to delete conversation')

      setConversations((prev) => {
        const nextConvs = prev.filter((c) => c.id !== id)
        let nextActiveId: string | null = conversationId
        if (conversationId === id) {
          nextActiveId = nextConvs.length > 0 ? nextConvs[0].id : null
        }

        if (!nextActiveId) {
          setConversationId(null)
          setMessages([])
        } else {
          // Fire-and-forget; state will update when messages load
          selectConversation(nextActiveId)
        }

        return nextConvs
      })
    } catch (error) {
      console.error('Failed to delete conversation:', error)
    }
  }

  const sendMessage = async () => {
    if (!input.trim() || isLoading) return

    const userMessage = input.trim()
    setInput('')
    let convId = conversationId
    if (!convId) {
      convId = `conv_${Date.now()}`
      setConversationId(convId)
    }

    const userMsg: Message = { role: 'user', content: userMessage }
    const firstTitle = userMessage.slice(0, 40) || 'New chat'

    // If this is a brand new conversation, optimistically add it to the sidebar
    if (!conversationId) {
      const nowIso = new Date().toISOString()
      setConversations((prev) => [
        {
          id: convId as string,
          title: firstTitle,
          createdAt: nowIso,
          updatedAt: nowIso,
          lastMessageSnippet: userMessage.slice(0, 80),
        },
        ...prev,
      ])
    }

    setMessages((prev) => [...prev, userMsg])
    setIsLoading(true)

    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: userMessage,
          conversation_id: convId,
        }),
      })

      if (!response.ok) throw new Error('Failed to send message')

      const data: ChatResponse = await response.json()

      const assistantMsg: Message = {
        role: 'assistant',
        content: data.response,
        toolCalls: data.tool_calls?.map(tc => ({ tool: tc.tool, args: tc.args, result: (tc as any).result })),
        sources: data.sources || [],
      }

      setMessages(prev => [...prev, assistantMsg])

      // Refresh conversations from backend so timestamps/snippets stay in sync
      try {
        const responseConvs = await fetch('/api/chat/conversations')
        if (responseConvs.ok) {
          const list = await responseConvs.json()
          if (Array.isArray(list)) {
            setConversations(list as ConversationSummary[])
          }
        }
      } catch (err) {
        console.error('Failed to refresh conversations:', err)
      }
    } catch (error) {
      console.error('Chat error:', error)
      setMessages(prev => [
        ...prev,
        { role: 'assistant', content: 'Sorry, something went wrong. Please try again.' },
      ])
    } finally {
      setIsLoading(false)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  return (
    <TooltipProvider delayDuration={0}>
      <div className="h-full flex">
        {/* Collapsible Sidebar */}
        <div 
          className={`border-r bg-card flex flex-col flex-shrink-0 transition-all duration-300 ease-in-out ${
            sidebarCollapsed ? 'w-14' : 'w-72'
          }`}
        >
          {/* Sidebar Header */}
          <div className="p-2 border-b flex items-center justify-between gap-2">
            {!sidebarCollapsed && (
              <span className="text-sm font-medium truncate">Chat History</span>
            )}
            <div className="flex items-center gap-1">
              {!sidebarCollapsed && (
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button size="icon" variant="ghost" className="h-8 w-8 rounded-lg" onClick={newConversation}>
                      <Plus className="h-4 w-4" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent side="bottom">New Chat</TooltipContent>
                </Tooltip>
              )}
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button 
                    size="icon" 
                    variant="ghost" 
                    className="h-8 w-8 rounded-lg"
                    onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
                  >
                    {sidebarCollapsed ? <PanelLeft className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
                  </Button>
                </TooltipTrigger>
                <TooltipContent side="right">{sidebarCollapsed ? 'Expand' : 'Collapse'}</TooltipContent>
              </Tooltip>
            </div>
          </div>

          {/* Search (expanded only) */}
          {!sidebarCollapsed && (
            <div className="p-2 border-b">
              <Input
                placeholder="Search chats..."
                value={chatSearchQuery}
                onChange={(e) => setChatSearchQuery(e.target.value)}
                className="h-8 text-xs rounded-lg"
              />
            </div>
          )}

          {/* Conversations List */}
          <ScrollArea className="flex-1">
            <div className="p-2 space-y-1">
              {sidebarCollapsed ? (
                // Collapsed: show icons only
                <>
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <Button size="icon" variant="ghost" className="w-full h-10 rounded-lg" onClick={newConversation}>
                        <Plus className="h-4 w-4" />
                      </Button>
                    </TooltipTrigger>
                    <TooltipContent side="right">New Chat</TooltipContent>
                  </Tooltip>
                  {filteredConversations.slice(0, 8).map((conv) => (
                    <Tooltip key={conv.id}>
                      <TooltipTrigger asChild>
                        <Button
                          size="icon"
                          variant={conv.id === conversationId ? 'secondary' : 'ghost'}
                          className="w-full h-10 rounded-lg"
                          onClick={() => selectConversation(conv.id)}
                        >
                          <MessageSquare className="h-4 w-4" />
                        </Button>
                      </TooltipTrigger>
                      <TooltipContent side="right" className="max-w-[200px]">
                        <p className="font-medium truncate">{conv.title}</p>
                      </TooltipContent>
                    </Tooltip>
                  ))}
                </>
              ) : (
                // Expanded view - full cards (match Meetings sidebar spacing)
                filteredConversations.length === 0 ? (
                  <div className="text-center py-8">
                    <MessageSquare className="h-10 w-10 mx-auto text-muted-foreground/30 mb-2" />
                    <p className="text-xs text-muted-foreground">No conversations yet</p>
                    <Button 
                      variant="outline" 
                      size="sm" 
                      className="mt-2 rounded-lg text-xs"
                      onClick={newConversation}
                    >
                      <Plus className="h-3 w-3 mr-1" /> New Chat
                    </Button>
                  </div>
                ) : (
                  filteredConversations.map((conv) => (
                    <div
                      key={conv.id}
                      className={`group p-2 rounded-xl text-xs cursor-pointer transition-all duration-200 ${
                        conv.id === conversationId
                          ? 'bg-primary/10 border border-primary/20'
                          : 'hover:bg-muted/80 border border-transparent'
                      }`}
                      onClick={() => selectConversation(conv.id)}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex-1 min-w-0">
                          {editingConversationId === conv.id ? (
                            <Input
                              value={editingConversationTitle}
                              onChange={(e) => setEditingConversationTitle(e.target.value)}
                              onClick={(e) => e.stopPropagation()}
                              onBlur={saveConversationTitle}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') { e.preventDefault(); saveConversationTitle(); }
                                else if (e.key === 'Escape') { setEditingConversationId(null); }
                              }}
                              className="h-6 text-xs rounded-md"
                            />
                          ) : (
                            <>
                              <div className="font-medium truncate flex items-center gap-1.5">
                                <MessageSquare className="h-3 w-3 text-primary/60 flex-shrink-0" />
                                <span className="truncate">
                                  {conv.title.length > 28 ? `${conv.title.slice(0, 28).trimEnd()}…` : conv.title}
                                </span>
                              </div>
                              <div className="flex items-center gap-2 mt-1 text-[10px] text-muted-foreground">
                                <span className="flex items-center gap-1">
                                  <Calendar className="h-3 w-3" />
                                  {conv.updatedAt ? new Date(conv.updatedAt).toLocaleDateString() : ''}
                                </span>
                              </div>
                            </>
                          )}
                        </div>
                        <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity flex-shrink-0">
                          <Button
                            type="button"
                            size="icon"
                            variant="ghost"
                            className="h-6 w-6 rounded-md"
                            onClick={(e) => { e.stopPropagation(); startEditingConversation(conv); }}
                          >
                            <Pencil className="h-3 w-3" />
                          </Button>
                          <Button
                            type="button"
                            size="icon"
                            variant="ghost"
                            className="h-6 w-6 rounded-md hover:bg-destructive/10 hover:text-destructive"
                            onClick={(e) => { e.stopPropagation(); deleteConversation(conv.id); }}
                          >
                            <Trash2 className="h-3 w-3" />
                          </Button>
                        </div>
                      </div>
                    </div>
                  ))
                )
              )}
            </div>
          </ScrollArea>
        </div>

        {/* Main Chat Panel */}
        <div className="flex-1 flex flex-col min-w-0">
          {/* Messages Area */}
          <ScrollArea className="flex-1">
            <div className="p-4">
              {messages.length === 0 ? (
                <div className="text-center text-muted-foreground py-16">
                  <div className="h-16 w-16 rounded-2xl bg-primary/10 flex items-center justify-center mx-auto mb-4">
                    <Bot className="h-8 w-8 text-primary/60" />
                  </div>
                  <p className="font-medium text-lg">Welcome to AI Workforce Assistant</p>
                  <p className="text-sm mt-2 max-w-md mx-auto">
                    I can help you manage meetings, extract action items, search across your data, and interact with Slack.
                  </p>
                </div>
              ) : (
                <div className="space-y-4 max-w-3xl mx-auto">
                  {messages.map((msg, idx) => (
                    <div
                      key={idx}
                      className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                    >
                      {msg.role === 'assistant' && (
                        <div className="w-8 h-8 rounded-xl bg-primary/10 flex items-center justify-center flex-shrink-0">
                          <Bot className="h-4 w-4 text-primary" />
                        </div>
                      )}
                      <div
                        className={`max-w-[85%] rounded-2xl px-4 py-3 ${
                          msg.role === 'user'
                            ? 'bg-primary text-primary-foreground rounded-br-md'
                            : 'bg-muted rounded-bl-md'
                        }`}
                      >
                        <p className="whitespace-pre-wrap text-sm leading-relaxed">{msg.content}</p>
                        {msg.toolCalls && msg.toolCalls.length > 0 && (
                          <div className="mt-2 pt-2 border-t border-border/30 space-y-2">
                            <div>
                              <p className="text-xs opacity-70 mb-1.5 flex items-center gap-1">
                                <Wrench className="h-3 w-3" /> Tools used:
                              </p>
                              <div className="flex flex-wrap gap-1">
                                {msg.toolCalls.map((tc, i) => (
                                  <Badge key={i} variant="secondary" className="text-xs rounded-full">
                                    {tc.tool}
                                  </Badge>
                                ))}
                              </div>
                            </div>

                            {/* Inline view of meeting data so user can see results even if LLM answer is short */}
                            {msg.role === 'assistant' && (
                              <>
                                {/* list_meetings results */}
                                {msg.toolCalls
                                  .filter(tc => tc.tool === 'list_meetings' && tc.result)
                                  .map((tc, i) => {
                                    const result = tc.result as any
                                    const meetings = Array.isArray(result?.meetings) ? result.meetings : []
                                    if (!meetings.length) return null
                                    return (
                                      <div key={`lm-${i}`} className="pt-2 border-t border-border/30">
                                        <p className="text-xs font-medium mb-1">Meetings from tool:</p>
                                        <ul className="space-y-1 max-h-40 overflow-auto pr-1 text-xs">
                                          {meetings.slice(0, 8).map((m: any) => (
                                            <li key={m.id} className="flex flex-col rounded-lg bg-background/60 px-2 py-1.5 border border-border/40">
                                              <span className="font-medium truncate">{m.title || m.id}</span>
                                              <span className="text-[10px] text-muted-foreground">
                                                {m.created_at || ''} · {m.project || 'No project'}
                                              </span>
                                              {m.summary && (
                                                <span className="text-[11px] text-muted-foreground mt-0.5 line-clamp-2">
                                                  {typeof m.summary === 'string' ? m.summary : JSON.stringify(m.summary)}
                                                </span>
                                              )}
                                            </li>
                                          ))}
                                        </ul>
                                      </div>
                                    )
                                  })}

                                {/* get_meeting_info results */}
                                {msg.toolCalls
                                  .filter(tc => tc.tool === 'get_meeting_info' && tc.result)
                                  .map((tc, i) => {
                                    const m = tc.result as any
                                    if (!m || m.error) return null
                                    return (
                                      <div key={`gmi-${i}`} className="pt-2 border-t border-border/30 text-xs space-y-1">
                                        <p className="font-medium">Meeting details from tool:</p>
                                        <p className="font-semibold truncate">{m.title || m.id}</p>
                                        <p className="text-[10px] text-muted-foreground">
                                          {m.created_at || ''} · {m.project || 'No project'}
                                        </p>
                                        {m.summary && (
                                          <p className="text-[11px] text-muted-foreground whitespace-pre-wrap max-h-32 overflow-auto pr-1">
                                            {typeof m.summary === 'string' ? m.summary : JSON.stringify(m.summary, null, 2)}
                                          </p>
                                        )}
                                        {m.action_items && (
                                          <p className="text-[11px] text-muted-foreground whitespace-pre-wrap max-h-32 overflow-auto pr-1 mt-1">
                                            <span className="font-semibold">Action items:</span>{' '}
                                            {typeof m.action_items === 'string'
                                              ? m.action_items
                                              : JSON.stringify(m.action_items, null, 2)}
                                          </p>
                                        )}
                                      </div>
                                    )
                                  })}
                              </>
                            )}
                          </div>
                        )}
                        {msg.role === 'assistant' && msg.sources && msg.sources.length > 0 && (
                          <div className="mt-2 pt-2 border-t border-border/30">
                            <p className="text-xs opacity-70 mb-1">Sources:</p>
                            <div className="flex flex-wrap gap-1">
                              {msg.sources.map((source, i) => (
                                <Badge key={i} variant="outline" className="text-xs rounded-full">
                                  {source}
                                </Badge>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                      {msg.role === 'user' && (
                        <div className="w-8 h-8 rounded-xl bg-secondary flex items-center justify-center flex-shrink-0">
                          <User className="h-4 w-4" />
                        </div>
                      )}
                    </div>
                  ))}
                  {isLoading && (
                    <div className="flex gap-3">
                      <div className="w-8 h-8 rounded-xl bg-primary/10 flex items-center justify-center">
                        <Bot className="h-4 w-4 text-primary" />
                      </div>
                      <div className="bg-muted rounded-2xl rounded-bl-md px-4 py-3">
                        <div className="flex items-center gap-2">
                          <Loader2 className="h-4 w-4 animate-spin" />
                          <span className="text-sm text-muted-foreground">Thinking...</span>
                        </div>
                      </div>
                    </div>
                  )}
                  <div ref={messagesEndRef} />
                </div>
              )}
            </div>
          </ScrollArea>

          {/* Input Area */}
          <div className="p-4 border-t bg-card/50 backdrop-blur-sm flex-shrink-0">
            <div className="flex gap-3 max-w-3xl mx-auto">
              <Textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask about meetings, action items, or search your data..."
                className="min-h-[48px] max-h-[120px] resize-none rounded-xl border-muted-foreground/20"
                disabled={isLoading}
              />
              <Button
                onClick={sendMessage}
                disabled={!input.trim() || isLoading}
                className="h-12 w-12 rounded-xl self-end"
                size="icon"
              >
                {isLoading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
              </Button>
            </div>
          </div>
        </div>
      </div>
    </TooltipProvider>
  )
}
