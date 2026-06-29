"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useFeed } from "@/lib/useFeed";
import type { ProjectSummary } from "@/lib/types";
import { NewProjectForm } from "@/components/NewProjectForm";
import { ProjectList } from "@/components/ProjectList";
import { ActivityFeed } from "@/components/ActivityFeed";
import { ProjectDetail } from "@/components/ProjectDetail";
import { MetricsBar } from "@/components/MetricsBar";
import { KnowledgeBase } from "@/components/KnowledgeBase";
import { Sidebar } from "@/components/Sidebar";
import { Hero } from "@/components/Hero";
import { ThemeToggle } from "@/components/ThemeToggle";
import { AgentSwarm } from "@/components/AgentSwarm";

type Mode = "workspace" | "knowledge";

export default function Dashboard() {
  const [mode, setMode] = useState<Mode>("workspace");
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const { events, state, clear } = useFeed();

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.listProjects();
      setProjects(list);
      setSelectedId((cur) => cur ?? (list.length ? list[0].id : null));
    } catch {
      /* backend may not be up yet; feed shows connection state */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Refresh the project list whenever new feed activity arrives.
  useEffect(() => {
    if (events.length) refresh();
  }, [events.length, refresh]);

  const onCreated = (id: number) => {
    setSelectedId(id);
    refresh();
  };

  return (
    <div className="shell">
      <Sidebar mode={mode} onMode={setMode} />

      <main className="main">
        <div className="app">
          <div className="topstrip">
            <span className={`conn ${state}`}>
              <span className="dot" />
              backend {state}
            </span>
            <ThemeToggle />
          </div>
        </div>

        <Hero />

        <div className="app">
          {mode === "workspace" ? (
            <>
              <MetricsBar refreshKey={events.length} />
              <AgentSwarm events={events} />
              <div className="grid" style={{ marginTop: 20 }}>
                <div className="col">
                  <NewProjectForm onCreated={onCreated} />
                  <ProjectList
                    projects={projects}
                    selectedId={selectedId}
                    onSelect={setSelectedId}
                    onRefresh={refresh}
                    loading={loading}
                  />
                </div>

                <div className="col">
                  <ProjectDetail projectId={selectedId} feedTick={events.length} />
                  <ActivityFeed events={events} state={state} onClear={clear} />
                </div>
              </div>
            </>
          ) : (
            <KnowledgeBase />
          )}
        </div>
      </main>
    </div>
  );
}
