import { useState, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { 
  Upload, 
  FileText, 
  Loader2, 
  CheckCircle2, 
  ListTodo,
  Sparkles,
  Trash2,
  Pencil,
  User,
  Clock,
  Send,
  PanelLeftClose,
  PanelLeft,
  Plus,
  Calendar,
  Search,
  Save,
  X,
  Edit3,
  RefreshCw
} from 'lucide-react'

interface Meeting {
  meeting_id: string
  title: string
  project?: string | null
  has_summary: boolean
  created_at: string
  transcript?: string
}

interface ActionItem {
  task: string
  owner: string
  deadline: string
  priority: string
}

const parseActionItemsText = (text: string): ActionItem[] => {
  // Normalize text: replace literal \n with actual newlines
  const normalizedText = text.replace(/\\n/g, '\n').replace(/\*\*/g, '')
  const lines = normalizedText.split('\n')
  const items: ActionItem[] = []

  for (let line of lines) {
    line = line.trim()
    if (!line) continue
    // Skip header lines
    if (line.startsWith('#') || line.startsWith('##')) continue
    // Remove bullet points
    if (line.startsWith('-') || line.startsWith('*') || line.match(/^\d+\./)) {
      line = line.replace(/^[-*]|^\d+\./, '').trim()
    }
    if (!line) continue

    // Try to parse structured format: Task: ... | Owner: ... | ...
    const parts = line.split('|').map((p) => p.trim()).filter(Boolean)
    const item: ActionItem = {
      task: '',
      owner: 'Unassigned',
      deadline: 'Not specified',
      priority: 'Medium',
    }

    if (parts.length > 1) {
      // Structured format
      for (const part of parts) {
        const colonIdx = part.indexOf(':')
        if (colonIdx === -1) continue
        const key = part.slice(0, colonIdx).trim().toLowerCase()
        const value = part.slice(colonIdx + 1).trim()

        if (key.includes('task') || key.includes('action')) {
          item.task = value
        } else if (key.includes('owner') || key.includes('assignee') || key.includes('who')) {
          item.owner = value || 'Unassigned'
        } else if (key.includes('deadline') || key.includes('due') || key.includes('date')) {
          item.deadline = value || 'Not specified'
        } else if (key.includes('priority')) {
          item.priority = value || 'Medium'
        }
      }
    } else {
      // Plain text - treat whole line as task
      item.task = line
    }

    if (item.task && item.task.length > 5) {
      items.push(item)
    }
  }

  // If no items parsed but we have text, create one item with the text
  if (!items.length && text.trim() && text.length > 10) {
    // Try to extract bullet points or numbered items
    const bulletMatches = normalizedText.match(/[-*•]\s*(.+?)(?=[-*•]|$)/g)
    if (bulletMatches && bulletMatches.length > 0) {
      for (const match of bulletMatches) {
        const task = match.replace(/^[-*•]\s*/, '').trim()
        if (task.length > 5) {
          items.push({
            task,
            owner: 'Unassigned',
            deadline: 'Not specified',
            priority: 'Medium',
          })
        }
      }
    }
    
    // Still no items? Show the whole text as one item
    if (!items.length) {
      items.push({
        task: normalizedText.slice(0, 500),
        owner: 'Unassigned',
        deadline: 'Not specified',
        priority: 'Medium',
      })
    }
  }

  return items
}

export function MeetingView() {
  const [meetings, setMeetings] = useState<Meeting[]>([])
  const [selectedMeeting, setSelectedMeeting] = useState<string | null>(null)
  const [transcript, setTranscript] = useState('')
  const [title, setTitle] = useState('')
  const [project, setProject] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [summary, setSummary] = useState<string | null>(null)
  const [actionItems, setActionItems] = useState<ActionItem[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [isProcessing, setIsProcessing] = useState(false)
  const [processingNotice, setProcessingNotice] = useState<string | null>(null)
  const [activeTab, setActiveTab] = useState<'summary' | 'actions'>('summary')
  const [editingMeetingId, setEditingMeetingId] = useState<string | null>(null)
  const [editingTitle, setEditingTitle] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState<any[] | null>(null)
  const [isSearching, setIsSearching] = useState(false)
  const [slackChannels, setSlackChannels] = useState<{ id: string; name: string }[]>([])
  const [selectedSlackChannelIds, setSelectedSlackChannelIds] = useState<string[]>([])
  const [isLoadingSlackChannels, setIsLoadingSlackChannels] = useState(false)
  const [isSendingSlack, setIsSendingSlack] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [showUploadForm, setShowUploadForm] = useState(false)
  const [meetingTranscript, setMeetingTranscript] = useState<string>('')
  const [isEditingTranscript, setIsEditingTranscript] = useState(false)
  const [editedTranscript, setEditedTranscript] = useState('')
  const [isSavingTranscript, setIsSavingTranscript] = useState(false)

  useEffect(() => {
    fetchMeetings()
    loadSlackChannels()
  }, [])

  const fetchMeetings = async () => {
    try {
      const response = await fetch('/api/meetings')
      if (response.ok) {
        const data = await response.json()
        setMeetings(data.meetings || [])
      }
    } catch (error) {
      console.error('Failed to fetch meetings:', error)
    }
  }

  const loadSlackChannels = async () => {
    setIsLoadingSlackChannels(true)
    try {
      const response = await fetch('/api/slack/channels')
      if (response.ok) {
        const data = await response.json()
        const chans = (data.channels || []) as { id: string; name: string }[]
        setSlackChannels(chans)
        // Keep previously selected IDs that still exist
        setSelectedSlackChannelIds((prev) =>
          prev.filter((id) => chans.some((c) => c.id === id))
        )
      }
    } catch (error) {
      console.error('Failed to load Slack channels:', error)
    } finally {
      setIsLoadingSlackChannels(false)
    }
  }

  const searchMeetings = async () => {
    if (!searchQuery.trim()) {
      setSearchResults(null)
      return
    }
    setIsSearching(true)
    try {
      const response = await fetch(`/api/meetings/search?query=${encodeURIComponent(searchQuery.trim())}`)
      if (response.ok) {
        const data = await response.json()
        setSearchResults(data.results || [])
      }
    } catch (error) {
      console.error('Failed to search meetings:', error)
    } finally {
      setIsSearching(false)
    }
  }

  const currentMeeting = selectedMeeting
    ? meetings.find((m) => m.meeting_id === selectedMeeting)
    : null

  const sendTextToSlack = async (text: string, channelIds: string[]) => {
    if (!text.trim() || channelIds.length === 0 || isSendingSlack) return
    setIsSendingSlack(true)
    try {
      await Promise.all(
        channelIds.map(async (channelId) => {
          const res = await fetch('/api/slack/send', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              channel: channelId,
              message: text,
            }),
          })
          if (!res.ok) {
            console.error('Failed to send meeting content to Slack', await res.text())
          }
        })
      )
    } catch (error) {
      console.error('Slack send error:', error)
    } finally {
      setIsSendingSlack(false)
    }
  }

  const formatActionItemsForSlack = () => {
    if (!actionItems.length) return ''
    const lines = actionItems.map((item) =>
      `- Task: ${item.task} | Owner: ${item.owner} | Deadline: ${item.deadline} | Priority: ${item.priority}`
    )
    return lines.join('\n')
  }

  const sendToSlack = async () => {
    if (selectedSlackChannelIds.length === 0) return
    const meetingTitle = currentMeeting?.title || 'Meeting'
    let text = ''
    if (summary) {
      text += `📋 *Summary for ${meetingTitle}*\n\n${summary}\n\n`
    }
    if (actionItems.length > 0) {
      text += `✅ *Action Items*\n\n${formatActionItemsForSlack()}`
    }
    if (text) {
      await sendTextToSlack(text, selectedSlackChannelIds)
    }
  }

  const loadMeetingDetails = async (meetingId: string) => {
    try {
      const response = await fetch(`/api/meetings/${meetingId}`)
      if (response.ok) {
        const data = await response.json()
        
        // Load transcript
        const rawTranscript = data.transcript || ''
        setMeetingTranscript(rawTranscript)
        setEditedTranscript(rawTranscript)
        setIsEditingTranscript(false)
        setProcessingNotice(null)
        
        // Load summary
        const rawSummary = data.summary
        if (typeof rawSummary === 'string') {
          setSummary(rawSummary)
        } else if (rawSummary) {
          setSummary(JSON.stringify(rawSummary, null, 2))
        } else {
          setSummary(null)
        }

        // Load action items
        const rawActions = data.action_items
        if (typeof rawActions === 'string') {
          setActionItems(parseActionItemsText(rawActions))
        } else if (Array.isArray(rawActions)) {
          setActionItems(
            rawActions
              .map((a: any) => ({
                task: a.task ?? '',
                owner: a.owner ?? 'Unassigned',
                deadline: a.deadline ?? 'Not specified',
                priority: a.priority ?? 'Medium',
              }))
              .filter((a: ActionItem) => a.task)
          )
        } else {
          setActionItems([])
        }
      }
    } catch (error) {
      console.error('Failed to load meeting details:', error)
    }
  }

  const saveTranscript = async () => {
    if (!selectedMeeting || !editedTranscript.trim()) return
    setIsSavingTranscript(true)
    try {
      const response = await fetch(`/api/meetings/${selectedMeeting}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ transcript: editedTranscript }),
      })
      if (response.ok) {
        setMeetingTranscript(editedTranscript)
        setIsEditingTranscript(false)
        // Clear summary/actions since transcript changed
        setSummary(null)
        setActionItems([])
        fetchMeetings() // Refresh list
      }
    } catch (error) {
      console.error('Failed to save transcript:', error)
    } finally {
      setIsSavingTranscript(false)
    }
  }

  const uploadMeeting = async () => {
    if (!title.trim() || (!transcript.trim() && !file)) return
    
    setIsLoading(true)
    try {
      let response: Response | null = null

      if (file) {
        const formData = new FormData()
        formData.append('title', title)
        if (project.trim()) {
          formData.append('project', project.trim())
        }
        formData.append('transcript', file)

        response = await fetch('/api/meetings/upload', {
          method: 'POST',
          body: formData,
        })
      } else {
        response = await fetch('/api/meetings', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title, transcript, project: project.trim() || null }),
        })
      }

      if (response && response.ok) {
        const data = await response.json()
        const meetingId = data.meeting_id
        setSelectedMeeting(meetingId)
        setActiveTab('summary')
        setProcessingNotice(null)
        setTranscript('')
        setTitle('')
        setProject('')
        setFile(null)
        fetchMeetings()

        // Immediately process summary and action items via Ollama
        if (meetingId) {
          setIsProcessing(true)
          try {
            const [summaryResp, actionsResp] = await Promise.all([
              fetch(`/api/meetings/${meetingId}/summarize`, { method: 'POST' }),
              fetch(`/api/meetings/${meetingId}/action-items`, { method: 'POST' }),
            ])

            if (summaryResp.ok) {
              const s = await summaryResp.json()
              if (s.status === 'model_unavailable') {
                setProcessingNotice(s.message || 'Summarizer model is not available yet.')
                setSummary(null)
              } else {
                setSummary(typeof s.summary === 'string' ? s.summary : JSON.stringify(s.summary, null, 2))
              }
            }

            if (actionsResp.ok) {
              const a = await actionsResp.json()
              if (a.status === 'model_unavailable') {
                setProcessingNotice((prev) => prev || a.message || 'Action-item model is not available yet.')
                setActionItems([])
              } else if (typeof a.action_items === 'string') {
                setActionItems(parseActionItemsText(a.action_items))
              } else if (Array.isArray(a.action_items)) {
                setActionItems(
                  a.action_items
                    .map((item: any) => ({
                      task: item.task ?? '',
                      owner: item.owner ?? 'Unassigned',
                      deadline: item.deadline ?? 'Not specified',
                      priority: item.priority ?? 'Medium',
                    }))
                    .filter((item: ActionItem) => item.task)
                )
              }
            }
          } catch (error) {
            console.error('Failed to process meeting with Ollama:', error)
          } finally {
            setIsProcessing(false)
          }
        }
      }
    } catch (error) {
      console.error('Failed to upload meeting:', error)
    } finally {
      setIsLoading(false)
    }
  }

  const retryProcessing = async () => {
    if (!selectedMeeting) return
    setIsProcessing(true)
    setProcessingNotice(null)
    try {
      const [summaryResp, actionsResp] = await Promise.all([
        fetch(`/api/meetings/${selectedMeeting}/summarize`, { method: 'POST' }),
        fetch(`/api/meetings/${selectedMeeting}/action-items`, { method: 'POST' }),
      ])

      if (summaryResp.ok) {
        const s = await summaryResp.json()
        if (s.status === 'model_unavailable') {
          setProcessingNotice(s.message || 'Summarizer model is not available yet.')
          setSummary(null)
        } else {
          setSummary(typeof s.summary === 'string' ? s.summary : JSON.stringify(s.summary, null, 2))
        }
      }

      if (actionsResp.ok) {
        const a = await actionsResp.json()
        if (a.status === 'model_unavailable') {
          setProcessingNotice((prev) => prev || a.message || 'Action-item model is not available yet.')
          setActionItems([])
        } else if (typeof a.action_items === 'string') {
          setActionItems(parseActionItemsText(a.action_items))
        } else if (Array.isArray(a.action_items)) {
          setActionItems(
            a.action_items
              .map((item: any) => ({
                task: item.task ?? '',
                owner: item.owner ?? 'Unassigned',
                deadline: item.deadline ?? 'Not specified',
                priority: item.priority ?? 'Medium',
              }))
              .filter((item: ActionItem) => item.task)
          )
        }
      }
    } catch (error) {
      console.error('Failed to reprocess meeting with Ollama:', error)
    } finally {
      setIsProcessing(false)
    }
  }

  const startEditingTitle = (meeting: Meeting) => {
    setEditingMeetingId(meeting.meeting_id)
    setEditingTitle(meeting.title)
  }

  const saveEditedTitle = async () => {
    if (!editingMeetingId || !editingTitle.trim()) {
      setEditingMeetingId(null)
      return
    }
    try {
      const response = await fetch(`/api/meetings/${editingMeetingId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: editingTitle.trim() }),
      })
      if (response.ok) {
        setMeetings((prev) => prev.map((m) => (
          m.meeting_id === editingMeetingId ? { ...m, title: editingTitle.trim() } : m
        )))
      }
    } catch (error) {
      console.error('Failed to update meeting title:', error)
    } finally {
      setEditingMeetingId(null)
    }
  }

  const deleteMeeting = async (meetingId: string) => {
    try {
      const response = await fetch(`/api/meetings/${meetingId}`, {
        method: 'DELETE',
      })
      if (response.ok) {
        setMeetings((prev) => prev.filter((m) => m.meeting_id !== meetingId))
        if (selectedMeeting === meetingId) {
          setSelectedMeeting(null)
          setSummary(null)
          setActionItems([])
        }
      }
    } catch (error) {
      console.error('Failed to delete meeting:', error)
    }
  }

  return (
    <TooltipProvider delayDuration={0}>
      <div className="h-full flex">
        {/* Collapsible Sidebar - Meetings List */}
        <div 
          className={`border-r bg-card flex flex-col flex-shrink-0 transition-all duration-300 ease-in-out ${
            sidebarCollapsed ? 'w-14' : 'w-72'
          }`}
        >
          {/* Sidebar Header */}
          <div className="p-2 border-b flex items-center justify-between gap-2">
            {!sidebarCollapsed && (
              <span className="text-sm font-medium truncate">Meetings</span>
            )}
            <div className="flex items-center gap-1">
              {!sidebarCollapsed && (
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button 
                      size="icon" 
                      variant="ghost" 
                      className="h-8 w-8 rounded-lg"
                      onClick={() => setShowUploadForm(!showUploadForm)}
                    >
                      <Plus className="h-4 w-4" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent side="bottom">New Meeting</TooltipContent>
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

          {/* Search (when expanded) */}
          {!sidebarCollapsed && (
            <div className="p-2 border-b">
              <div className="flex gap-1.5">
                <Input
                  placeholder="Search..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="h-8 text-xs rounded-lg"
                />
                <Button
                  variant="outline"
                  size="icon"
                  className="h-8 w-8 rounded-lg flex-shrink-0"
                  onClick={searchMeetings}
                  disabled={isSearching}
                >
                  {isSearching ? <Loader2 className="h-3 w-3 animate-spin" /> : <Search className="h-3 w-3" />}
                </Button>
              </div>
              {searchResults && (
                <p className="mt-1 text-[10px] text-muted-foreground">
                  Found {searchResults.length} chunks
                </p>
              )}
            </div>
          )}

          {/* Meetings List */}
          <ScrollArea className="flex-1">
            <div className="p-2 space-y-1">
              {sidebarCollapsed ? (
                // Collapsed view - icons only
                <>
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <Button 
                        size="icon" 
                        variant="ghost" 
                        className="w-full h-10 rounded-lg"
                        onClick={() => { setSidebarCollapsed(false); setShowUploadForm(true); }}
                      >
                        <Plus className="h-4 w-4" />
                      </Button>
                    </TooltipTrigger>
                    <TooltipContent side="right">New Meeting</TooltipContent>
                  </Tooltip>
                  {meetings.slice(0, 10).map((meeting) => (
                    <Tooltip key={meeting.meeting_id}>
                      <TooltipTrigger asChild>
                        <Button
                          size="icon"
                          variant={meeting.meeting_id === selectedMeeting ? 'secondary' : 'ghost'}
                          className="w-full h-10 rounded-lg"
                          onClick={() => {
                            setSelectedMeeting(meeting.meeting_id)
                            setActiveTab('summary')
                            setSummary(null)
                            setActionItems([])
                            loadMeetingDetails(meeting.meeting_id)
                          }}
                        >
                          {meeting.has_summary ? (
                            <CheckCircle2 className="h-4 w-4 text-green-500" />
                          ) : (
                            <FileText className="h-4 w-4" />
                          )}
                        </Button>
                      </TooltipTrigger>
                      <TooltipContent side="right" className="max-w-[200px]">
                        <p className="font-medium truncate">{meeting.title}</p>
                        <p className="text-xs text-muted-foreground">{new Date(meeting.created_at).toLocaleDateString()}</p>
                      </TooltipContent>
                    </Tooltip>
                  ))}
                </>
              ) : (
                // Expanded view - full cards
                meetings.length === 0 ? (
                  <div className="text-center py-8">
                    <FileText className="h-10 w-10 mx-auto text-muted-foreground/30 mb-2" />
                    <p className="text-xs text-muted-foreground">No meetings yet</p>
                    <Button 
                      variant="outline" 
                      size="sm" 
                      className="mt-2 rounded-lg text-xs"
                      onClick={() => setShowUploadForm(true)}
                    >
                      <Plus className="h-3 w-3 mr-1" /> Upload
                    </Button>
                  </div>
                ) : (
                  meetings.map((meeting) => (
                    <div
                      key={meeting.meeting_id}
                      className={`group p-2.5 rounded-xl text-xs cursor-pointer transition-all duration-200 ${
                        meeting.meeting_id === selectedMeeting
                          ? 'bg-primary/10 border border-primary/20'
                          : 'hover:bg-muted/80 border border-transparent'
                      }`}
                      onClick={() => {
                        setSelectedMeeting(meeting.meeting_id)
                        setShowUploadForm(false)
                        setActiveTab('summary')
                        setSummary(null)
                        setActionItems([])
                        loadMeetingDetails(meeting.meeting_id)
                      }}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex-1 min-w-0">
                          {editingMeetingId === meeting.meeting_id ? (
                            <Input
                              value={editingTitle}
                              onChange={(e) => setEditingTitle(e.target.value)}
                              onClick={(e) => e.stopPropagation()}
                              onBlur={saveEditedTitle}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter') { e.preventDefault(); saveEditedTitle(); }
                                else if (e.key === 'Escape') { setEditingMeetingId(null); }
                              }}
                              className="h-6 text-xs rounded-md"
                            />
                          ) : (
                            <>
                              <div className="font-medium truncate flex items-center gap-1.5">
                                {meeting.has_summary && <CheckCircle2 className="h-3 w-3 text-green-500 flex-shrink-0" />}
                                {meeting.title}
                              </div>
                              <div className="flex items-center gap-2 mt-1 text-[10px] text-muted-foreground">
                                <span className="flex items-center gap-1">
                                  <Calendar className="h-3 w-3" />
                                  {new Date(meeting.created_at).toLocaleDateString()}
                                </span>
                                {meeting.project && (
                                  <Badge variant="outline" className="text-[9px] h-4 px-1.5 rounded-full">
                                    {meeting.project}
                                  </Badge>
                                )}
                              </div>
                            </>
                          )}
                        </div>
                        <div className="flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
                          <Button
                            type="button"
                            size="icon"
                            variant="ghost"
                            className="h-6 w-6 rounded-md"
                            onClick={(e) => { e.stopPropagation(); startEditingTitle(meeting); }}
                          >
                            <Pencil className="h-3 w-3" />
                          </Button>
                          <Button
                            type="button"
                            size="icon"
                            variant="ghost"
                            className="h-6 w-6 rounded-md hover:bg-destructive/10 hover:text-destructive"
                            onClick={(e) => { e.stopPropagation(); deleteMeeting(meeting.meeting_id); }}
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

        {/* Main Content Area */}
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
          <ScrollArea className="flex-1">
            <div className="p-6 max-w-6xl mx-auto space-y-6">
              
              {/* Upload Form - Shown when toggled or no meetings */}
              {(showUploadForm || (!selectedMeeting && meetings.length === 0)) && (
                <Card className="rounded-2xl border-dashed">
                  <CardHeader className="pb-4">
                    <CardTitle className="flex items-center gap-2 text-lg">
                      <div className="h-9 w-9 rounded-xl bg-primary/10 flex items-center justify-center">
                        <Upload className="h-5 w-5 text-primary" />
                      </div>
                      Upload Meeting Transcript
                    </CardTitle>
                    <CardDescription>
                      Upload a transcript file or paste text to extract summaries and action items
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid grid-cols-2 gap-3">
                      <Input
                        placeholder="Meeting title..."
                        value={title}
                        onChange={(e) => setTitle(e.target.value)}
                        className="rounded-xl"
                      />
                      <Input
                        placeholder="Project (optional)"
                        value={project}
                        onChange={(e) => setProject(e.target.value)}
                        className="rounded-xl"
                      />
                    </div>
                    <Input
                      type="file"
                      accept=".txt,.pdf,.doc,.docx,.md"
                      onChange={(e) => setFile(e.target.files?.[0] || null)}
                      className="rounded-xl"
                    />
                    <p className="text-xs text-muted-foreground">
                      Supported formats: TXT, PDF, DOCX, DOC, MD
                    </p>
                    <Textarea
                      placeholder="Or paste your meeting transcript here..."
                      value={transcript}
                      onChange={(e) => setTranscript(e.target.value)}
                      className="min-h-[180px] rounded-xl resize-none"
                    />
                    <div className="flex gap-2">
                      <Button 
                        onClick={uploadMeeting} 
                        disabled={(!transcript.trim() && !file) || !title.trim() || isLoading}
                        className="flex-1 rounded-xl"
                      >
                        {isLoading ? (
                          <><Loader2 className="h-4 w-4 mr-2 animate-spin" /> Processing...</>
                        ) : (
                          <><Sparkles className="h-4 w-4 mr-2" /> Analyze with AI</>
                        )}
                      </Button>
                      {showUploadForm && selectedMeeting && (
                        <Button 
                          variant="outline" 
                          onClick={() => setShowUploadForm(false)}
                          className="rounded-xl"
                        >
                          Cancel
                        </Button>
                      )}
                    </div>
                  </CardContent>
                </Card>
              )}

              {/* Meeting Details - Two Column Layout */}
              {selectedMeeting && !showUploadForm ? (
                <>
                  {/* Meeting Header */}
                  <div className="flex items-center justify-between mb-4">
                    <div>
                      <h2 className="text-xl font-semibold">
                        {meetings.find(m => m.meeting_id === selectedMeeting)?.title || 'Meeting'}
                      </h2>
                      <p className="text-sm text-muted-foreground">
                        {meetings.find(m => m.meeting_id === selectedMeeting)?.created_at 
                          ? new Date(meetings.find(m => m.meeting_id === selectedMeeting)!.created_at).toLocaleString()
                          : ''}
                      </p>
                    </div>
                  </div>

                  {/* Two Column Grid - ~30% / 70% on desktop */}
                  <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                    {/* LEFT COLUMN - Source & Controls (30%) */}
                    <div className="space-y-4 lg:col-span-1">
                      {/* Source/Transcript Card */}
                      <Card className="rounded-2xl">
                        <CardHeader className="pb-3">
                          <div className="flex items-center justify-between">
                            <CardTitle className="flex items-center gap-2 text-base">
                              <FileText className="h-4 w-4" />
                              Source Transcript
                            </CardTitle>
                            <div className="flex gap-1">
                              {isEditingTranscript ? (
                                <>
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    className="h-8 rounded-lg"
                                    onClick={() => {
                                      setIsEditingTranscript(false)
                                      setEditedTranscript(meetingTranscript)
                                    }}
                                  >
                                    <X className="h-4 w-4 mr-1" /> Cancel
                                  </Button>
                                  <Button
                                    size="sm"
                                    className="h-8 rounded-lg"
                                    onClick={saveTranscript}
                                    disabled={isSavingTranscript}
                                  >
                                    {isSavingTranscript ? (
                                      <Loader2 className="h-4 w-4 animate-spin mr-1" />
                                    ) : (
                                      <Save className="h-4 w-4 mr-1" />
                                    )}
                                    Save
                                  </Button>
                                </>
                              ) : (
                                <Button
                                  size="sm"
                                  variant="outline"
                                  className="h-8 rounded-lg"
                                  onClick={() => setIsEditingTranscript(true)}
                                >
                                  <Edit3 className="h-4 w-4 mr-1" /> Edit
                                </Button>
                              )}
                            </div>
                          </div>
                        </CardHeader>
                        <CardContent>
                          {isEditingTranscript ? (
                            <Textarea
                              value={editedTranscript}
                              onChange={(e) => setEditedTranscript(e.target.value)}
                              className="min-h-[320px] rounded-xl resize-none font-mono text-xs"
                              placeholder="Edit transcript..."
                            />
                          ) : (
                            <ScrollArea className="h-[320px] rounded-xl border p-3 bg-muted/30">
                              <pre className="text-xs whitespace-pre-wrap font-mono leading-relaxed">
                                {meetingTranscript || 'No transcript available.'}
                              </pre>
                            </ScrollArea>
                          )}
                        </CardContent>
                      </Card>

                      {/* Re-analyze Button */}
                      <Button
                        onClick={retryProcessing}
                        disabled={isProcessing}
                        className="w-full rounded-xl"
                      >
                        {isProcessing ? (
                          <><Loader2 className="h-4 w-4 animate-spin mr-2" /> Processing...</>
                        ) : (
                          <><RefreshCw className="h-4 w-4 mr-2" /> Re-analyze with AI</>
                        )}
                      </Button>

                      {processingNotice && (
                        <Card className="rounded-2xl border-amber-200 bg-amber-50/60 dark:bg-amber-950/20 dark:border-amber-900">
                          <CardContent className="pt-4">
                            <p className="text-xs text-amber-800 dark:text-amber-200">{processingNotice}</p>
                          </CardContent>
                        </Card>
                      )}

                      {/* Slack Share Section */}
                      <Card className="rounded-2xl">
                        <CardHeader className="pb-3">
                          <CardTitle className="flex items-center gap-2 text-base">
                            <Send className="h-4 w-4" />
                            Share to Slack
                          </CardTitle>
                        </CardHeader>
                        <CardContent>
                          <div className="flex flex-wrap gap-2 mb-3">
                            {isLoadingSlackChannels ? (
                              <Loader2 className="h-4 w-4 animate-spin" />
                            ) : slackChannels.length === 0 ? (
                              <p className="text-xs text-muted-foreground">No Slack channels available</p>
                            ) : (
                              slackChannels.slice(0, 8).map((ch) => (
                                <Badge
                                  key={ch.id}
                                  variant={selectedSlackChannelIds.includes(ch.id) ? 'default' : 'outline'}
                                  className="cursor-pointer rounded-full text-xs"
                                  onClick={() => {
                                    setSelectedSlackChannelIds(prev =>
                                      prev.includes(ch.id)
                                        ? prev.filter(id => id !== ch.id)
                                        : [...prev, ch.id]
                                    )
                                  }}
                                >
                                  #{ch.name}
                                </Badge>
                              ))
                            )}
                          </div>
                          <Button
                            size="sm"
                            className="rounded-xl w-full"
                            disabled={selectedSlackChannelIds.length === 0 || isSendingSlack || (!summary && actionItems.length === 0)}
                            onClick={sendToSlack}
                          >
                            {isSendingSlack ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Send className="h-4 w-4 mr-2" />}
                            Send to {selectedSlackChannelIds.length} channel{selectedSlackChannelIds.length !== 1 ? 's' : ''}
                          </Button>
                        </CardContent>
                      </Card>
                    </div>

                    {/* RIGHT COLUMN - Summary & Action Items (70%) */}
                    <div className="space-y-4 lg:col-span-2">
                      {/* Tab Buttons */}
                      <div className="flex gap-2">
                        <Button
                          variant={activeTab === 'summary' ? 'default' : 'outline'}
                          size="sm"
                          className="rounded-xl flex-1"
                          onClick={() => setActiveTab('summary')}
                        >
                          <Sparkles className="h-4 w-4 mr-2" />
                          Summary
                        </Button>
                        <Button
                          variant={activeTab === 'actions' ? 'default' : 'outline'}
                          size="sm"
                          className="rounded-xl flex-1"
                          onClick={() => setActiveTab('actions')}
                        >
                          <ListTodo className="h-4 w-4 mr-2" />
                          Actions ({actionItems.length})
                        </Button>
                      </div>

                      {/* Summary Tab */}
                      {activeTab === 'summary' && (
                        <Card className="rounded-2xl">
                          <CardHeader className="pb-3">
                            <CardTitle className="flex items-center gap-2 text-base">
                              <Sparkles className="h-4 w-4 text-primary" />
                              AI Summary
                            </CardTitle>
                            <CardDescription className="text-xs text-muted-foreground mt-1">
                              Model: Ollama · gemma3n-summarizer
                            </CardDescription>
                          </CardHeader>
                          <CardContent>
                            {summary ? (
                              <ScrollArea className="h-[460px]">
                                <div className="prose prose-sm dark:prose-invert max-w-none pr-4 text-sm">
                                  <ReactMarkdown
                                    components={{
                                      h1: ({children}) => <h2 className="text-lg font-bold mt-4 mb-2">{children}</h2>,
                                      h2: ({children}) => <h3 className="text-base font-semibold mt-3 mb-2">{children}</h3>,
                                      h3: ({children}) => <h4 className="text-sm font-semibold mt-2 mb-1">{children}</h4>,
                                      p: ({children}) => <p className="mb-2 leading-relaxed">{children}</p>,
                                      ul: ({children}) => <ul className="list-disc pl-4 mb-2 space-y-1">{children}</ul>,
                                      ol: ({children}) => <ol className="list-decimal pl-4 mb-2 space-y-1">{children}</ol>,
                                      li: ({children}) => <li className="leading-relaxed">{children}</li>,
                                      strong: ({children}) => <strong className="font-semibold">{children}</strong>,
                                    }}
                                  >
                                    {summary}
                                  </ReactMarkdown>
                                </div>
                              </ScrollArea>
                            ) : isProcessing ? (
                              <div className="flex items-center gap-2 py-8 text-muted-foreground justify-center">
                                <Loader2 className="h-5 w-5 animate-spin" />
                                <span>Generating summary...</span>
                              </div>
                            ) : (
                              <div className="text-center py-8">
                                <Sparkles className="h-10 w-10 mx-auto text-muted-foreground/30 mb-2" />
                                <p className="text-sm text-muted-foreground">
                                  No summary yet. Click "Re-analyze with AI" to generate.
                                </p>
                              </div>
                            )}
                          </CardContent>
                        </Card>
                      )}

                      {/* Action Items Tab */}
                      {activeTab === 'actions' && (
                        <Card className="rounded-2xl">
                          <CardHeader className="pb-3">
                            <CardTitle className="flex items-center gap-2 text-base">
                              <ListTodo className="h-4 w-4 text-primary" />
                              Action Items
                            </CardTitle>
                            <CardDescription className="text-xs text-muted-foreground mt-1">
                              Model: Ollama · gemma3n-action-items
                            </CardDescription>
                          </CardHeader>
                          <CardContent>
                            {actionItems.length > 0 ? (
                              <ScrollArea className="h-[460px]">
                                <div className="space-y-3 pr-4">
                                  {actionItems.map((item, idx) => (
                                    <div key={idx} className="p-3 rounded-xl bg-muted/50 border">
                                      <p className="font-medium text-sm leading-relaxed">{item.task}</p>
                                      <div className="flex flex-wrap gap-2 mt-2">
                                        <Badge variant="outline" className="rounded-full text-xs">
                                          <User className="h-3 w-3 mr-1" />
                                          {item.owner}
                                        </Badge>
                                        <Badge variant="outline" className="rounded-full text-xs">
                                          <Clock className="h-3 w-3 mr-1" />
                                          {item.deadline}
                                        </Badge>
                                        <Badge 
                                          variant={item.priority === 'High' ? 'destructive' : item.priority === 'Medium' ? 'default' : 'secondary'}
                                          className="rounded-full text-xs"
                                        >
                                          {item.priority}
                                        </Badge>
                                      </div>
                                    </div>
                                  ))}
                                </div>
                              </ScrollArea>
                            ) : isProcessing ? (
                              <div className="flex items-center gap-2 py-8 text-muted-foreground justify-center">
                                <Loader2 className="h-5 w-5 animate-spin" />
                                <span>Extracting action items...</span>
                              </div>
                            ) : (
                              <div className="text-center py-8">
                                <ListTodo className="h-10 w-10 mx-auto text-muted-foreground/30 mb-2" />
                                <p className="text-sm text-muted-foreground">
                                  No action items found. Click "Re-analyze with AI" to extract.
                                </p>
                              </div>
                            )}
                          </CardContent>
                        </Card>
                      )}
                    </div>
                  </div>
                </>
              ) : !showUploadForm && meetings.length > 0 ? (
                <div className="text-center py-16">
                  <div className="h-16 w-16 rounded-2xl bg-muted flex items-center justify-center mx-auto mb-4">
                    <FileText className="h-8 w-8 text-muted-foreground/60" />
                  </div>
                  <p className="text-muted-foreground">Select a meeting from the sidebar</p>
                  <p className="text-sm text-muted-foreground mt-1">or upload a new transcript</p>
                  <Button 
                    variant="outline" 
                    className="mt-4 rounded-xl"
                    onClick={() => setShowUploadForm(true)}
                  >
                    <Plus className="h-4 w-4 mr-2" /> Upload Transcript
                  </Button>
                </div>
              ) : null}
            </div>
          </ScrollArea>
        </div>
      </div>
    </TooltipProvider>
  )
}
