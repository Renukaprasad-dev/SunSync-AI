"use client";

import React, { useState, useEffect, useCallback } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Sun, Zap, Sliders, LineChart, Cpu, CloudSun, History, FileCheck, RefreshCw, Menu, X, User } from "lucide-react";
import { getHealth, getStoredUserSession, UserSession, API_BASE_URL } from "@/lib/api";
import { HealthResponse } from "@/lib/types";

export function Navbar() {
  const pathname = usePathname();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthStatus, setHealthStatus] = useState<"checking" | "connected" | "degraded" | "ephemeral" | "offline">("checking");
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState<boolean>(false);
  const [sessionRestarted, setSessionRestarted] = useState(false);
  const [userSession, setUserSessionState] = useState<UserSession | null>(null);

  // Close mobile drawer on route navigation
  useEffect(() => {
    setIsMobileMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    const onSessionRestarted = () => setSessionRestarted(true);
    window.addEventListener("sunsync-session-restarted", onSessionRestarted);
    return () => window.removeEventListener("sunsync-session-restarted", onSessionRestarted);
  }, []);

  useEffect(() => {
    const syncSession = () => {
      setUserSessionState(getStoredUserSession());
    };
    syncSession();
    window.addEventListener("sunsync-auth-changed", syncSession);
    return () => window.removeEventListener("sunsync-auth-changed", syncSession);
  }, []);

  const checkHealth = useCallback(async () => {
    setIsRefreshing(true);
    try {
      const data = await getHealth();
      setHealth(data);
      if (data.status === "degraded" || data.degraded) {
        setHealthStatus("degraded");
      } else if (data.storage_mode === "memory") {
        setHealthStatus("ephemeral");
      } else {
        setHealthStatus("connected");
      }
    } catch {
      setHealth(null);
      setHealthStatus("offline");
    } finally {
      setIsRefreshing(false);
    }
  }, []);

  useEffect(() => {
    checkHealth();
    // Periodically re-check health every 30 seconds
    const interval = setInterval(checkHealth, 30000);
    return () => clearInterval(interval);
  }, [checkHealth]);

  const navLinks = [
    { href: "/", label: "Overview", icon: Zap },
    { href: "/dashboard", label: "Dashboard", icon: LineChart },
    { href: "/history", label: "History", icon: History },
    { href: "/bill-check", label: "Bill Check", icon: FileCheck },
    { href: "/simulator", label: "What-If Simulator", icon: Sliders },
    { href: "/setup", label: "Machine Setup", icon: Cpu },
    { href: "/forecast", label: "Solar Forecast", icon: CloudSun },
  ];

  return (
    <header className="sticky top-0 z-50 w-full border-b border-slate-800 bg-slate-950/80 backdrop-blur-md">
      {sessionRestarted && (
        <div role="status" className="bg-amber-950/80 border-b border-amber-700/50 px-4 py-2 text-center text-xs text-amber-200">
          Your anonymous session expired. A new private workspace was started; the previous workspace is not linked to it.
          <button className="ml-2 underline" onClick={() => setSessionRestarted(false)}>Dismiss</button>
        </div>
      )}
      {healthStatus === "degraded" && (
        <div role="status" className="bg-amber-950/70 border-b border-amber-800/40 px-4 py-1.5 text-center text-xs text-amber-300 flex items-center justify-center gap-2">
          <span>⚠️</span>
          <span>Database unavailable — SunSync AI is temporarily using in-memory storage. Changes made now are not permanently saved and may be lost if the backend restarts. Avoid entering important production data until the database connection is restored.</span>
        </div>
      )}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <Link href="/" className="flex items-center gap-2.5 group">
          <div className="w-9 h-9 rounded-lg bg-gradient-to-tr from-amber-500 to-amber-300 flex items-center justify-center text-slate-950 shadow-md shadow-amber-500/20 group-hover:scale-105 transition-transform">
            <Sun className="w-5 h-5 fill-slate-950 stroke-slate-950" />
          </div>
          <div className="flex flex-col">
            <span className="font-bold text-lg tracking-tight text-white flex items-center gap-1.5">
              SunSync <span className="text-amber-400 font-extrabold text-sm px-1.5 py-0.5 rounded bg-amber-400/10 border border-amber-400/20">AI</span>
            </span>
            <span className="text-[10px] text-slate-400 uppercase tracking-widest font-semibold">Industrial Energy MILP</span>
          </div>
        </Link>

        <nav className="hidden lg:flex items-center gap-1.5">
          {navLinks.map((link) => {
            const Icon = link.icon;
            const active = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                className={`flex items-center gap-2 px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${
                  active
                    ? "bg-blue-600/20 text-blue-400 border border-blue-500/30"
                    : "text-slate-300 hover:text-white hover:bg-slate-800/60"
                }`}
              >
                <Icon className={`w-4 h-4 ${active ? "text-blue-400" : "text-slate-400"}`} />
                {link.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-2.5">
          {/* Backend Health Status Badge */}
          <button
            onClick={checkHealth}
            title={
              healthStatus === "connected"
                ? `Backend Online (${health?.storage_mode}, durable) at ${API_BASE_URL} - Click to refresh`
                : healthStatus === "degraded"
                ? `Backend Degraded (Supabase unreachable, operating in temporary, non-durable memory storage) at ${API_BASE_URL} - Click to refresh`
                : healthStatus === "ephemeral"
                ? `Backend Online (${health?.storage_mode}, ephemeral memory) at ${API_BASE_URL} - Click to refresh`
                : healthStatus === "offline"
                ? `Cannot reach backend at ${API_BASE_URL} (is port 8000 running?) - Click to retry`
                : `Checking backend health at ${API_BASE_URL}...`
            }
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border transition-colors ${
              healthStatus === "connected"
                ? "bg-emerald-950/60 border-emerald-700/60 text-emerald-400 hover:bg-emerald-900/60"
                : healthStatus === "degraded"
                ? "bg-amber-950/60 border-amber-600/60 text-amber-300 hover:bg-amber-900/60"
                : healthStatus === "ephemeral"
                ? "bg-amber-950/60 border-amber-700/60 text-amber-400 hover:bg-amber-900/60"
                : healthStatus === "offline"
                ? "bg-rose-950/60 border-rose-700/60 text-rose-400 hover:bg-rose-900/60"
                : "bg-slate-900 border-slate-700 text-slate-400"
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                healthStatus === "connected"
                  ? "bg-emerald-400 animate-pulse"
                  : healthStatus === "degraded"
                  ? "bg-amber-400 animate-pulse"
                  : healthStatus === "ephemeral"
                  ? "bg-amber-400"
                  : healthStatus === "offline"
                  ? "bg-rose-500"
                  : "bg-slate-400 animate-pulse"
              }`}
            />
            <span className="hidden sm:inline">
              {healthStatus === "connected"
                ? `API: ${health?.storage_mode || "online"}`
                : healthStatus === "degraded"
                ? "API: degraded (fallback)"
                : healthStatus === "ephemeral"
                ? "API: memory"
                : healthStatus === "offline"
                ? "API Offline"
                : "Checking..."}
            </span>
            <RefreshCw className={`w-3 h-3 ml-0.5 ${isRefreshing ? "animate-spin" : "opacity-60"}`} />
          </button>

          {/* Authentication Status / Sign In */}
          {userSession ? (
            <div
              className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-900 border border-slate-800 text-xs"
              title={`Logged in as ${userSession.user.email}`}
            >
              <span className="w-2 h-2 rounded-full bg-emerald-400" />
              <span className="text-slate-300 font-medium max-w-[120px] truncate">
                {userSession.user.full_name || userSession.user.email}
              </span>
            </div>
          ) : (
            <Link
              href="/login"
              className={`hidden sm:inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-md border transition-colors ${
                pathname === "/login" || pathname === "/register"
                  ? "bg-amber-400/15 border-amber-400/40 text-amber-300"
                  : "bg-slate-900/80 border-slate-800 text-slate-300 hover:text-white hover:bg-slate-800/80"
              }`}
            >
              <User className="w-3.5 h-3.5 text-amber-400" />
              <span>Sign In</span>
            </Link>
          )}

          <Link
            href="/dashboard"
            className="hidden sm:inline-flex items-center justify-center text-xs font-semibold px-3 py-1.5 rounded-md bg-amber-500 text-slate-950 hover:bg-amber-400 transition-colors shadow-sm"
          >
            Launch Live Demo
          </Link>

          {/* Mobile Hamburger Toggle Button */}
          <button
            type="button"
            onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
            className="lg:hidden p-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 focus:outline-none focus:ring-2 focus:ring-amber-400/50 transition-colors"
            aria-expanded={isMobileMenuOpen}
            aria-label="Toggle navigation menu"
          >
            {isMobileMenuOpen ? (
              <X className="w-5 h-5" />
            ) : (
              <Menu className="w-5 h-5" />
            )}
          </button>
        </div>
      </div>

      {/* Mobile Drawer Menu */}
      {isMobileMenuOpen && (
        <div className="lg:hidden border-b border-slate-800 bg-slate-950/95 backdrop-blur-xl px-4 pt-2 pb-6 space-y-1 shadow-2xl animate-in slide-in-from-top-2">
          {navLinks.map((link) => {
            const Icon = link.icon;
            const active = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                className={`flex items-center justify-between px-3.5 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  active
                    ? "bg-blue-600/20 text-blue-400 border border-blue-500/30"
                    : "text-slate-300 hover:text-white hover:bg-slate-800/60"
                }`}
              >
                <div className="flex items-center gap-3">
                  <Icon className={`w-4 h-4 ${active ? "text-blue-400" : "text-slate-400"}`} />
                  <span>{link.label}</span>
                </div>
                {active && (
                  <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-blue-500/20 text-blue-300">
                    Active
                  </span>
                )}
              </Link>
            );
          })}

          {/* Mobile Auth Button */}
          <div className="pt-2">
            {userSession ? (
              <div className="flex items-center justify-between px-3.5 py-2.5 rounded-lg bg-slate-900 border border-slate-800 text-xs">
                <div className="flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-emerald-400" />
                  <span className="text-slate-200 font-medium truncate" title={userSession.user.email}>
                    {userSession.user.full_name || userSession.user.email}
                  </span>
                </div>
                <span className="text-[10px] text-emerald-400 uppercase font-bold tracking-wider">Account Active</span>
              </div>
            ) : (
              <Link
                href="/login"
                className={`flex items-center justify-between px-3.5 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  pathname === "/login" || pathname === "/register"
                    ? "bg-amber-400/15 border border-amber-400/40 text-amber-300"
                    : "text-slate-300 hover:text-white hover:bg-slate-800/60"
                }`}
              >
                <div className="flex items-center gap-3">
                  <User className="w-4 h-4 text-amber-400" />
                  <span>Sign In / Register</span>
                </div>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300">
                  Account
                </span>
              </Link>
            )}
          </div>

          <div className="pt-3 border-t border-slate-800/80">
            <Link
              href="/dashboard"
              className="w-full flex items-center justify-center text-xs font-bold py-2.5 rounded-lg bg-amber-500 text-slate-950 hover:bg-amber-400 transition-colors shadow-sm"
            >
              Launch Live Decision Support
            </Link>
          </div>
        </div>
      )}
    </header>
  );
}
