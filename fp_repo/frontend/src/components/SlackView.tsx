import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { 
  Slack as SlackIcon,
  Hash,
  MessageCircle,
  RefreshCw,
  Loader2,
  User,
  Clock,
  Smile,
  PanelLeftClose,
  PanelLeft
} from 'lucide-react'

interface SlackChannel {
  channel_id: string
  name: string
  is_private?: boolean
}

interface SlackMessage {
  channel_id: string
  message_ts: string
  user_id: string | null
  text: string
  thread_ts: string | null
  is_deleted?: boolean
  edited_at?: string | null
  reactions?: { name: string; count: number }[] | null
  files?: { id?: string; name?: string; title?: string }[] | null
  created_at: string
  updated_at: string
}

interface SlackSyncState {
  last_full_sync?: string
  last_incremental_sync?: string
  last_run_mode?: string
  incremental_lookback_hours?: number
  total_messages?: number
  last_incremental_message_count?: number
}

export function SlackView() {
  const [channels, setChannels] = useState<SlackChannel[]>([])
  const [selectedChannelId, setSelectedChannelId] = useState<string | null>(null)
  const [messages, setMessages] = useState<SlackMessage[]>([])
  const [isLoadingChannels, setIsLoadingChannels] = useState(false)
  const [isLoadingMessages, setIsLoadingMessages] = useState(false)
  const [syncState, setSyncState] = useState<SlackSyncState | null>(null)
  const [openThreads, setOpenThreads] = useState<Record<string, boolean>>({})
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)

  useEffect(() => {
    fetchChannels()
    fetchSyncState()
  }, [])

  const fetchChannels = async () => {
    setIsLoadingChannels(true)
    try {
      const res = await fetch('/api/slack/cache/channels')
      if (res.ok) {
        const data = await res.json()
        setChannels(data.channels || [])
      }
    } catch (err) {
      console.error('Failed to fetch Slack channels:', err)
    } finally {
      setIsLoadingChannels(false)
    }
  }

  const fetchSyncState = async () => {
    try {
      const res = await fetch('/api/slack/sync-state')
      if (res.ok) {
        const data = await res.json()
        setSyncState(data || null)
      }
    } catch (err) {
      console.error('Failed to fetch Slack sync state:', err)
    }
  }

  const fetchMessages = async (channelId: string) => {
    setIsLoadingMessages(true)
    try {
      const res = await fetch(`/api/slack/cache/channels/${channelId}/messages?limit=300`)
      if (res.ok) {
        const data = await res.json()
        setMessages(data.messages || [])
      }
    } catch (err) {
      console.error('Failed to fetch Slack messages:', err)
    } finally {
      setIsLoadingMessages(false)
    }
  }

  const selectChannel = (channelId: string) => {
    setSelectedChannelId(channelId)
    setMessages([])
    setOpenThreads({})
    fetchMessages(channelId)
  }

  const toggleThread = (threadTs: string) => {
    setOpenThreads(prev => ({ ...prev, [threadTs]: !prev[threadTs] }))
  }

  const formatTimestamp = (iso: string | undefined) => {
    if (!iso) return ''
    const d = new Date(iso)
    if (Number.isNaN(d.getTime())) return ''
    return d.toLocaleString()
  }

  const groupedByThread = () => {
    const byTs: Record<string, SlackMessage> = {}
    const replies: Record<string, SlackMessage[]> = {}

    for (const m of messages) {
      const threadTs = m.thread_ts || m.message_ts
      if (!threadTs) continue

      if (!byTs[threadTs]) {
        byTs[threadTs] = m.thread_ts ? messages.find(x => x.message_ts === threadTs) || m : m
      }

      if (m.thread_ts && m.thread_ts === threadTs && m.message_ts !== threadTs) {
        if (!replies[threadTs]) replies[threadTs] = []
        replies[threadTs].push(m)
      }
    }

    const roots = Object.values(byTs).sort((a, b) => a.created_at.localeCompare(b.created_at))
    return { roots, replies }
  }

  const { roots, replies } = groupedByThread()

  const selectedChannel = channels.find(c => c.channel_id === selectedChannelId)

  return (
    <TooltipProvider delayDuration={0}>
      <div className="h-full flex">
        {/* Collapsible channels sidebar */}
        <div 
          className={`border-r bg-card flex flex-col flex-shrink-0 transition-all duration-300 ease-in-out ${
            sidebarCollapsed ? 'w-14' : 'w-64'
          }`}
        >
          {/* Sidebar Header */}
          <div className="p-2 border-b flex items-center justify-between gap-2">
            {!sidebarCollapsed && (
              <div className="flex items-center gap-2">
                <SlackIcon className="h-5 w-5 text-primary" />
                <span className="text-sm font-medium">Channels</span>
              </div>
            )}
            <div className="flex items-center gap-1">
              {!sidebarCollapsed && (
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button size="icon" variant="ghost" className="h-8 w-8 rounded-lg" onClick={fetchChannels} disabled={isLoadingChannels}>
                      <RefreshCw className={`h-4 w-4 ${isLoadingChannels ? 'animate-spin' : ''}`} />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent side="bottom">Refresh</TooltipContent>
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

          {/* Sync Status (when expanded) */}
          {!sidebarCollapsed && syncState && (
            <div className="px-3 py-2 border-b text-[10px] text-muted-foreground">
              Last sync: {syncState.last_incremental_sync ? formatTimestamp(syncState.last_incremental_sync) : 'never'}
            </div>
          )}

          {/* Channels List */}
          <ScrollArea className="flex-1">
            <div className="p-2 space-y-1">
              {sidebarCollapsed ? (
                // Collapsed view - icons only
                <>
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <Button size="icon" variant="ghost" className="w-full h-10 rounded-lg" onClick={fetchChannels} disabled={isLoadingChannels}>
                        <RefreshCw className={`h-4 w-4 ${isLoadingChannels ? 'animate-spin' : ''}`} />
                      </Button>
                    </TooltipTrigger>
                    <TooltipContent side="right">Refresh Channels</TooltipContent>
                  </Tooltip>
                  {channels.slice(0, 10).map((ch) => (
                    <Tooltip key={ch.channel_id}>
                      <TooltipTrigger asChild>
                        <Button
                          size="icon"
                          variant={ch.channel_id === selectedChannelId ? 'secondary' : 'ghost'}
                          className="w-full h-10 rounded-lg"
                          onClick={() => selectChannel(ch.channel_id)}
                        >
                          <Hash className="h-4 w-4" />
                        </Button>
                      </TooltipTrigger>
                      <TooltipContent side="right">#{ch.name}</TooltipContent>
                    </Tooltip>
                  ))}
                </>
              ) : (
                // Expanded view
                isLoadingChannels ? (
                  <div className="flex items-center justify-center py-8 text-muted-foreground">
                    <Loader2 className="h-4 w-4 animate-spin mr-2" /> Loading...
                  </div>
                ) : channels.length === 0 ? (
                  <div className="text-center py-8">
                    <SlackIcon className="h-10 w-10 mx-auto text-muted-foreground/30 mb-2" />
                    <p className="text-xs text-muted-foreground">No channels synced</p>
                  </div>
                ) : (
                  channels.map((ch) => (
                    <div
                      key={ch.channel_id}
                      className={`p-2.5 rounded-xl text-xs cursor-pointer transition-all duration-200 ${
                        ch.channel_id === selectedChannelId
                          ? 'bg-primary/10 border border-primary/20'
                          : 'hover:bg-muted/80 border border-transparent'
                      }`}
                      onClick={() => selectChannel(ch.channel_id)}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <Hash className="h-3 w-3 flex-shrink-0" />
                          <span className="truncate font-medium">{ch.name}</span>
                        </div>
                        {ch.is_private && (
                          <Badge variant="outline" className="text-[9px] h-4 px-1.5 rounded-full flex-shrink-0">
                            private
                          </Badge>
                        )}
                      </div>
                    </div>
                  ))
                )
              )}
            </div>
          </ScrollArea>
        </div>

        {/* Messages panel */}
        <div className="flex-1 flex flex-col min-w-0">
          {/* Fixed header */}
          <div className="p-4 border-b bg-card/50 backdrop-blur-sm flex-shrink-0">
            <div className="flex items-center justify-between gap-2">
              <div>
                <div className="flex items-center gap-2">
                  <div className="h-9 w-9 rounded-xl bg-primary/10 flex items-center justify-center">
                    <MessageCircle className="h-5 w-5 text-primary" />
                  </div>
                  <div>
                    <h2 className="font-semibold">{selectedChannel ? `#${selectedChannel.name}` : 'Select a channel'}</h2>
                    <p className="text-xs text-muted-foreground">
                      {selectedChannel ? `${messages.length} cached messages` : 'Read-only view from local cache'}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Scrollable messages area */}
          <ScrollArea className="flex-1">
            <div className="p-4">
          {!selectedChannel && (
            <div className="h-full flex items-center justify-center text-muted-foreground text-sm">
              Select a channel from the left to view its cached history.
            </div>
          )}

          {selectedChannel && (
            <div className="space-y-3 max-w-4xl">
                {isLoadingMessages ? (
                  <div className="flex items-center justify-center py-8 text-muted-foreground">
                    <Loader2 className="h-4 w-4 animate-spin mr-2" /> Loading messages...
                  </div>
                ) : roots.length === 0 ? (
                  <p className="text-sm text-muted-foreground py-4">
                    No cached messages for this channel yet.
                  </p>
                ) : (
                  roots.map((root) => {
                    const threadReplies = replies[root.message_ts] || []
                    const open = openThreads[root.message_ts] || false
                    const showThreadToggle = threadReplies.length > 0

                    const isDeleted = root.is_deleted
                    const hasEdits = !!root.edited_at

                    return (
                      <div key={root.message_ts} className="border rounded-lg p-3 space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-2 text-xs text-muted-foreground">
                            <User className="h-3 w-3" />
                            <span>{root.user_id || 'unknown'}</span>
                            <Clock className="h-3 w-3 ml-2" />
                            <span>{formatTimestamp(root.created_at)}</span>
                          </div>
                          <div className="flex items-center gap-1">
                            {hasEdits && (
                              <Badge variant="outline" className="text-[10px]">
                                edited
                              </Badge>
                            )}
                            {isDeleted && (
                              <Badge variant="destructive" className="text-[10px]">
                                deleted
                              </Badge>
                            )}
                          </div>
                        </div>

                        <p className={`text-sm whitespace-pre-wrap ${isDeleted ? 'italic text-muted-foreground' : ''}`}>
                          {isDeleted ? '(message deleted)' : root.text}
                        </p>

                        {root.files && root.files.length > 0 && (
                          <div className="mt-1 flex flex-wrap gap-2 text-[11px] text-muted-foreground">
                            {root.files.map((f, idx) => (
                              <Badge key={f.id || idx} variant="outline" className="text-[10px]">
                                📎 {f.title || f.name || 'file'}
                              </Badge>
                            ))}
                          </div>
                        )}

                        {root.reactions && root.reactions.length > 0 && (
                          <div className="mt-1 flex flex-wrap gap-1 text-[11px]">
                            {root.reactions.map((r, idx) => (
                              <Badge key={`${r.name}-${idx}`} variant="outline" className="flex items-center gap-1 text-[10px]">
                                <Smile className="h-3 w-3" />:{r.name}: × {r.count}
                              </Badge>
                            ))}
                          </div>
                        )}

                        {showThreadToggle && (
                          <button
                            type="button"
                            onClick={() => toggleThread(root.message_ts)}
                            className="mt-2 inline-flex items-center gap-1 text-xs text-primary hover:underline"
                          >
                            <MessageCircle className="h-3 w-3" />
                            {open ? 'Hide' : 'Show'} thread ({threadReplies.length} replies)
                          </button>
                        )}

                        {open && threadReplies.length > 0 && (
                          <div className="mt-2 border-l pl-3 space-y-2">
                            {threadReplies.map((m) => {
                              const deleted = m.is_deleted
                              const edited = !!m.edited_at
                              return (
                                <div key={m.message_ts} className="space-y-1">
                                  <div className="flex items-center justify-between gap-2">
                                    <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
                                      <User className="h-3 w-3" />
                                      <span>{m.user_id || 'unknown'}</span>
                                      <Clock className="h-3 w-3 ml-2" />
                                      <span>{formatTimestamp(m.created_at)}</span>
                                    </div>
                                    <div className="flex items-center gap-1">
                                      {edited && (
                                        <Badge variant="outline" className="text-[10px]">
                                          edited
                                        </Badge>
                                      )}
                                      {deleted && (
                                        <Badge variant="destructive" className="text-[10px]">
                                          deleted
                                        </Badge>
                                      )}
                                    </div>
                                  </div>
                                  <p className={`text-xs whitespace-pre-wrap ${deleted ? 'italic text-muted-foreground' : ''}`}>
                                    {deleted ? '(message deleted)' : m.text}
                                  </p>
                                </div>
                              )
                            })}
                          </div>
                        )}
                      </div>
                    )
                  })
                )}
            </div>
          )}
            </div>
          </ScrollArea>
        </div>
      </div>
    </TooltipProvider>
  )
}
