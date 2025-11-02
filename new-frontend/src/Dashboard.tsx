import React, { useRef, useState, useEffect } from "react";
import { motion, useTransform, useReducedMotion } from "framer-motion";
import { Rocket, CheckCircle2, Send, RefreshCw } from "lucide-react";
import confetti from "canvas-confetti";
import {
  useMouseGlow, AuroraVideoBG, AuroraRibbons, CursorTrail, BokehOrbs, NoiseOverlay,
  GlassPane, MagneticButton
} from "./ui";

// API Configuration
const isLocal = window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
const API_BASE_URL = isLocal ? "http://localhost:8000/api" : "/api";
const DEMO_CALENDAR_ICS_URL = "";

// Types
interface Task {
  id: string;
  title: string;
  dueDate: string | null;
  duration: number | null;
  planDay: string;
  needsClarification: boolean;
  pendingQuestions: string[];
  calendarEventId: string | null;
  isExternal: boolean;
  contactName: string | null;
  persistentHash: string | null;
}

interface AppState {
  tasks: Task[];
}

interface EmailData {
  to_email: string;
  to_name: string;
  subject: string;
  body: string;
  context_used: number;
  context_summary: string;
}

// Task List Component
const TaskList: React.FC<{ tasks: Task[]; onDelete: (id: string) => void; title: string }> = ({ tasks, onDelete, title }) => {
  if (tasks.length === 0) return null;

  const formatDate = (dateStr: string | null) => {
    if (!dateStr) return "";
    const date = new Date(dateStr);
    const duration = 60; // Default duration
    const endTime = new Date(date.getTime() + duration * 60000);
    const dateFormat = { month: 'short' as const, day: 'numeric' as const };
    const timeFormat = { hour: 'numeric' as const, minute: '2-digit' as const };
    const dateStrFormatted = date.toLocaleDateString(undefined, dateFormat);
    const startTimeStr = date.toLocaleTimeString(undefined, timeFormat);
    const endTimeStr = endTime.toLocaleTimeString(undefined, timeFormat);
    return `${dateStrFormatted}, ${startTimeStr} - ${endTimeStr}`;
  };

  return (
    <div className="mb-8">
      <h2 className="mb-4 text-xl font-semibold text-white">{title}</h2>
      <GlassPane className="divide-y divide-white/10">
        {tasks.map((task) => (
          <motion.div
            key={task.id}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="flex items-center justify-between p-4 hover:bg-white/5 transition-colors"
          >
            <div className="flex-1">
              <div className="font-medium text-white">{task.title}</div>
              {task.dueDate && (
                <div className="mt-1 text-sm text-zinc-400">{formatDate(task.dueDate)}</div>
              )}
            </div>
            <motion.button
              whileHover={{ scale: 1.1 }}
              whileTap={{ scale: 0.9 }}
              onClick={() => {
                confetti({ particleCount: 50, spread: 70, origin: { y: 0.6 } });
                onDelete(task.id);
              }}
              className="ml-4 flex h-8 w-8 items-center justify-center rounded-full bg-green-500/20 text-green-400 hover:bg-green-500/30 transition-colors"
            >
              <CheckCircle2 className="h-4 w-4" />
            </motion.button>
          </motion.div>
        ))}
      </GlassPane>
    </div>
  );
};

// Clarify Section Component
const ClarifySection: React.FC<{
  tasks: Task[];
  onClarify: (taskId: string, question: string, answer: string) => void;
}> = ({ tasks, onClarify }) => {
  const clarifyTasks = tasks.filter(t => t.needsClarification);
  if (clarifyTasks.length === 0) return null;

  const [answers, setAnswers] = useState<Record<string, string>>({});

  return (
    <GlassPane className="mb-8 border-yellow-500/30 bg-yellow-500/10">
      <div className="p-6">
        <h2 className="mb-4 text-xl font-semibold text-yellow-200">Clarification Needed</h2>
        <div className="space-y-4">
          {clarifyTasks.map((task) => {
            const question = task.pendingQuestions[0] || "Needs information";
            return (
              <div key={task.id} className="rounded-lg border border-yellow-500/20 bg-white/5 p-4">
                <p className="font-medium text-white">{task.title}</p>
                <p className="mt-1 text-sm text-zinc-300">{question}</p>
                <div className="mt-3 flex gap-2">
                  <input
                    type="text"
                    value={answers[task.id] || ""}
                    onChange={(e) => setAnswers({ ...answers, [task.id]: e.target.value })}
                    placeholder="Type email or answer..."
                    className="flex-1 rounded-lg border border-white/10 bg-white/5 px-4 py-2 text-white placeholder-zinc-500 focus:border-cyan-400/50 focus:outline-none"
                  />
                  <MagneticButton
                    onClick={() => {
                      const answer = answers[task.id]?.trim();
                      if (answer) {
                        onClarify(task.id, question, answer);
                        setAnswers({ ...answers, [task.id]: "" });
                      }
                    }}
                    className="px-4 py-2"
                  >
                    Save
                  </MagneticButton>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </GlassPane>
  );
};

// Email Modal Component
const EmailModal: React.FC<{
  emailData: EmailData | null;
  onClose: () => void;
  onSend: (to: string, subject: string, body: string) => Promise<void>;
}> = ({ emailData, onClose, onSend }) => {
  const [subject, setSubject] = useState(emailData?.subject || "");
  const [body, setBody] = useState(emailData?.body || "");
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (emailData) {
      setSubject(emailData.subject);
      setBody(emailData.body);
    }
  }, [emailData]);

  if (!emailData) return null;

  const handleSend = async () => {
    setSending(true);
    try {
      await onSend(emailData.to_email, subject, body);
      confetti({ particleCount: 100, spread: 70, origin: { y: 0.5 } });
      onClose();
    } catch (error) {
      alert("Failed to send email. Please try again.");
    } finally {
      setSending(false);
    }
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm"
      onClick={onClose}
    >
      <motion.div
        initial={{ scale: 0.9, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        exit={{ scale: 0.9, opacity: 0 }}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-2xl rounded-3xl border border-white/10 bg-zinc-900/95 backdrop-blur-xl shadow-2xl"
      >
        <div className="border-b border-white/10 p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-2xl font-semibold text-white">Review Email</h2>
            <button
              onClick={onClose}
              className="text-zinc-400 hover:text-white transition-colors"
            >
              ×
            </button>
          </div>
        </div>
        <div className="p-6 space-y-4">
          <div>
            <label className="block text-sm font-medium text-zinc-300 mb-2">To:</label>
            <div className="text-white">{emailData.to_name} ({emailData.to_email})</div>
          </div>
          <div>
            <label className="block text-sm font-medium text-zinc-300 mb-2">Subject:</label>
            <input
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="w-full rounded-lg border border-white/10 bg-white/5 px-4 py-2 text-white focus:border-cyan-400/50 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-zinc-300 mb-2">Message:</label>
            <textarea
              value={body}
              onChange={(e) => setBody(e.target.value)}
              rows={10}
              className="w-full rounded-lg border border-white/10 bg-white/5 px-4 py-2 text-white focus:border-cyan-400/50 focus:outline-none resize-none"
            />
          </div>
          <div className="rounded-lg bg-white/5 p-3 text-xs text-zinc-400">
            <strong>Context:</strong> Used {emailData.context_used} emails. {emailData.context_summary}
          </div>
        </div>
        <div className="border-t border-white/10 p-6 flex justify-end gap-3">
          <MagneticButton onClick={onClose} className="bg-white/10">
            Cancel
          </MagneticButton>
          <MagneticButton
            onClick={handleSend}
            disabled={sending}
            className="bg-cyan-500/20 hover:bg-cyan-500/30"
          >
            {sending ? "Sending..." : "Send Email"}
          </MagneticButton>
        </div>
      </motion.div>
    </motion.div>
  );
};

// Input Bar Component
const InputBar: React.FC<{
  onSend: (text: string) => void;
  onSync: () => void;
  disabled: boolean;
  placeholder: string;
  syncing: boolean;
}> = ({ onSend, onSync, disabled, placeholder, syncing }) => {
  const [input, setInput] = useState("");

  const handleSend = () => {
    const text = input.trim();
    if (text && !disabled) {
      onSend(text);
      setInput("");
    }
  };

  return (
    <div className="fixed bottom-0 left-0 right-0 z-40 border-t border-white/10 bg-zinc-900/95 backdrop-blur-xl">
      <div className="mx-auto max-w-4xl px-6 py-4">
        <div className="flex gap-3">
          <MagneticButton
            onClick={onSync}
            disabled={syncing}
            className="bg-white/10"
          >
            <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} />
            <span>{syncing ? "Syncing..." : "Sync All"}</span>
          </MagneticButton>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyPress={(e) => e.key === "Enter" && handleSend()}
            placeholder={placeholder}
            disabled={disabled}
            className="flex-1 rounded-2xl border border-white/10 bg-white/5 px-6 py-3 text-white placeholder-zinc-500 focus:border-cyan-400/50 focus:outline-none disabled:opacity-50 disabled:cursor-not-allowed"
          />
          <MagneticButton
            onClick={handleSend}
            disabled={disabled || !input.trim()}
            className="bg-cyan-500/20 hover:bg-cyan-500/30 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Send className="h-4 w-4" />
          </MagneticButton>
        </div>
      </div>
    </div>
  );
};

// Main Dashboard Component
export default function Dashboard({ onGoHome }: { onGoHome?: () => void }) {
  const { x, y, ref } = useMouseGlow();
  const glowX = useTransform(x, (v) => v - 250);
  const glowY = useTransform(y, (v) => v - 250);
  const rm = useReducedMotion();

  const [state, setState] = useState<AppState>({ tasks: [] });
  const [isFetching, setIsFetching] = useState(false);
  const [hasSynced, setHasSynced] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [emailModal, setEmailModal] = useState<EmailData | null>(null);
  const [placeholder, setPlaceholder] = useState("Tap 'Sync All' to begin...");

  // Fetch state from backend
  const fetchState = async (force: boolean = false) => {
    if (isFetching && !force) return null;
    setIsFetching(true);
    try {
      const res = await fetch(`${API_BASE_URL}/demo_state`);
      if (!res.ok) throw new Error(`Failed to fetch state: ${res.status}`);
      const data = await res.json();
      setState(data);
      return data; // Return the data for comparison
    } catch (err) {
      console.error("Error fetching state:", err);
      setPlaceholder("Error: Could not load tasks.");
      return null;
    } finally {
      setIsFetching(false);
    }
  };

  // Delete task - ensure it has persistentHash
  const deleteTask = async (taskId: string) => {
    const taskToDelete = state.tasks.find(t => t.id === taskId);
    if (!taskToDelete) return;

    // Optimistic update
    setState({
      tasks: state.tasks.filter(t => t.id !== taskId)
    });

    try {
      // Make sure we send the taskId - backend will handle persistentHash
      const response = await fetch(`${API_BASE_URL}/delete_task`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ taskId })
      });

      const result = await response.json();
      if (!result.ok) {
        console.error("Failed to delete task:", result.message);
        // Revert optimistic update on error
        await fetchState();
        return;
      }

      // Refresh state to ensure sync
      await fetchState();
    } catch (err) {
      console.error("Error deleting task:", err);
      // Revert optimistic update on error
      await fetchState();
    }
  };

  // Clarify task
  const handleClarify = async (taskId: string, question: string, answer: string) => {
    const isValidEmail = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(answer);
    if (question.includes("email") && !isValidEmail) {
      alert("Please enter a valid email address.");
      return;
    }

    try {
      await fetch(`${API_BASE_URL}/clarify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ taskID: taskId, question, answer })
      });
      await new Promise(r => setTimeout(r, 2000));
      await fetchState();
    } catch (err) {
      console.error("Error sending clarification:", err);
    }
  };

  // Sync all
  const runFullSync = async () => {
    setSyncing(true);
    setPlaceholder("Syncing all sources...");
    try {
      await fetch(`${API_BASE_URL}/sync_all`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: DEMO_CALENDAR_ICS_URL })
      });
      await new Promise(r => setTimeout(r, 8000));
      await fetchState();
      setPlaceholder("Sync complete! You can now add tasks.");
      setHasSynced(true);
    } catch (err) {
      setPlaceholder("Error: Full sync failed.");
    }
    setSyncing(false);
  };

  // Send text to agent
  const sendToAgent = async (text: string) => {
    if (!hasSynced) {
      alert("Please tap 'Sync All' first!");
      return;
    }
    
    setPlaceholder("Processing...");
    try {
      // Check if this is an email command
      if (text.toLowerCase().includes("email") && (text.toLowerCase().includes(" to ") || text.toLowerCase().includes(" about "))) {
        await handleEmailCommand(text);
        return;
      }

      const res = await fetch(`${API_BASE_URL}/parse_and_plan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text })
      });
      
      if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(errorData.message || `Agent returned status ${res.status}`);
      }
      
      const result = await res.json();
      console.log("Agent response:", result);
      
      setPlaceholder("Processing... (this may take a few seconds)");
      // Wait longer for AI processing and smart scheduling
      await new Promise(r => setTimeout(r, 5000));
      
      // Poll for state updates - check if tasks were added
      const initialState = await fetchState();
      const lastTaskCount = initialState?.tasks?.length || state.tasks.length;
      let attempts = 0;
      const maxAttempts = 15;
      
      while (attempts < maxAttempts) {
        await new Promise(r => setTimeout(r, 1000));
        const currentState = await fetchState(true); // Force fetch even if already fetching
        
        // If tasks increased, assume it's working
        if (currentState && currentState.tasks.length > lastTaskCount) {
          console.log(`Tasks updated! Was ${lastTaskCount}, now ${currentState.tasks.length}`);
          break;
        }
        
        attempts++;
      }
      
      setPlaceholder("Done! You can add more tasks.");
    } catch (err) {
      console.error("Error calling agent:", err);
      setPlaceholder(`Error: ${err instanceof Error ? err.message : 'Agent failed. Try again.'}`);
      // Still refresh state to see if anything was added
      await fetchState();
    }
  };

  // Handle email command
  const handleEmailCommand = async (text: string) => {
    const emailMatch = text.match(/email\s+(.+?)\s+about\s+(.+)/i);
    if (!emailMatch) {
      alert("Please use format: 'email [person] about [topic]'");
      setPlaceholder("Type or use your keyboard mic...");
      return;
    }

    const toName = emailMatch[1].trim();
    const purpose = emailMatch[2].trim();

    try {
      const response = await fetch(`${API_BASE_URL}/draft_email`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ to_name: toName, purpose, tone: "auto" })
      });

      const data = await response.json();
      if (!data.ok) {
        alert(data.message);
        setPlaceholder("Type or use your keyboard mic...");
        return;
      }

      setEmailModal(data);
      setPlaceholder("Type or use your keyboard mic...");
    } catch (error) {
      console.error("Error drafting email:", error);
      alert("Failed to draft email. Please try again.");
      setPlaceholder("Type or use your keyboard mic...");
    }
  };

  // Send email
  const sendEmail = async (to: string, subject: string, body: string) => {
    const response = await fetch(`${API_BASE_URL}/send_email`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ to_email: to, subject, body })
    });

    const result = await response.json();
    if (!result.ok) {
      throw new Error(result.message || "Failed to send email");
    }
  };

  // Initial fetch
  useEffect(() => {
    fetchState();
  }, []);

  // Organize tasks
  const clarifyTasks = state.tasks.filter(t => t.needsClarification);
  const otherTasks = state.tasks.filter(t => !t.needsClarification);
  const todayTasks = otherTasks.filter(t => t.planDay === "today");
  const tomorrowTasks = otherTasks.filter(t => t.planDay === "tomorrow");
  const inboxTasks = otherTasks.filter(t => t.planDay === "unscheduled");

  return (
    <div ref={ref} className="min-h-screen w-full bg-[#050810] text-zinc-100 selection:bg-cyan-400/20 pb-32">
      {/* FX layers */}
      <AuroraVideoBG />
      <AuroraRibbons />
      <BokehOrbs />
      {!rm && <CursorTrail />}
      <NoiseOverlay />
      {!rm && (
        <motion.div style={{ x: glowX, y: glowY }} className="pointer-events-none fixed -z-10 h-[520px] w-[520px] rounded-full bg-[radial-gradient(circle_at_center,rgba(56,189,248,0.18),rgba(56,189,248,0)_70%)] mix-blend-screen" />
      )}

      {/* Nav */}
      <nav className="mx-auto flex max-w-7xl items-center justify-between px-6 py-6">
        <motion.div 
          initial={{ y: -10, opacity: 0 }} 
          animate={{ y: 0, opacity: 1 }} 
          className={`flex items-center gap-3 ${onGoHome ? 'cursor-pointer hover:opacity-80 transition-opacity' : ''}`}
          onClick={onGoHome}
        >
          <div className="relative grid h-9 w-9 place-items-center rounded-xl bg-white/10 backdrop-blur">
            <Rocket className="h-5 w-5" />
            <span className="absolute -right-1 -top-1 h-3 w-3 animate-ping rounded-full bg-cyan-400/80" />
          </div>
          <span className="text-lg font-semibold tracking-tight">FlowPilot</span>
        </motion.div>
      </nav>

      {/* Main Content */}
      <div className="mx-auto max-w-4xl px-6 py-8">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="mb-8"
        >
          <h1 className="text-4xl font-bold tracking-tight mb-2">
            Turn chaos into <span className="bg-gradient-to-r from-sky-400 to-cyan-300 bg-clip-text text-transparent">planned focus</span>
          </h1>
          <p className="text-zinc-300">
            Your AI-powered calendar assistant. Sync, schedule, and manage tasks effortlessly.
          </p>
        </motion.div>

        {/* Clarify Section */}
        {clarifyTasks.length > 0 && (
          <ClarifySection tasks={clarifyTasks} onClarify={handleClarify} />
        )}

        {/* Task Lists */}
        {todayTasks.length > 0 && <TaskList tasks={todayTasks} onDelete={deleteTask} title="Today" />}
        {tomorrowTasks.length > 0 && <TaskList tasks={tomorrowTasks} onDelete={deleteTask} title="Tomorrow" />}
        {inboxTasks.length > 0 && <TaskList tasks={inboxTasks} onDelete={deleteTask} title="Inbox (AI is scheduling...)" />}

        {/* Empty State */}
        {state.tasks.length === 0 && (
          <GlassPane className="p-12 text-center">
            <p className="text-zinc-400">
              {hasSynced ? "All clear! Use the text bar to add tasks." : "Tap 'Sync All' to load your life."}
            </p>
          </GlassPane>
        )}
      </div>

      {/* Input Bar */}
      <InputBar
        onSend={sendToAgent}
        onSync={runFullSync}
        disabled={!hasSynced}
        placeholder={placeholder}
        syncing={syncing}
      />

      {/* Email Modal */}
      {emailModal && (
        <EmailModal
          emailData={emailModal}
          onClose={() => setEmailModal(null)}
          onSend={sendEmail}
        />
      )}
    </div>
  );
}
