"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Sun,
  Lock,
  Mail,
  User,
  Eye,
  EyeOff,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  ArrowLeft,
  Sparkles,
  ShieldCheck,
} from "lucide-react";
import {
  loginUser,
  registerUser,
  getStoredAnonymousSession,
  getStoredUserSession,
  AnonymousSession,
} from "@/lib/api";

interface AuthCardProps {
  initialMode?: "login" | "register";
}

export function AuthCard({ initialMode = "login" }: AuthCardProps) {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [claimWorkspace, setClaimWorkspace] = useState(true);
  const [anonSession, setAnonSession] = useState<AnonymousSession | null>(null);

  const [isLoading, setIsLoading] = useState(false);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [alreadyLoggedIn, setAlreadyLoggedIn] = useState(false);

  useEffect(() => {
    // Check if user is already authenticated
    const existing = getStoredUserSession();
    if (existing) {
      setAlreadyLoggedIn(true);
    }

    // Inspect if an anonymous session with a valid site is present
    const session = getStoredAnonymousSession();
    if (session && session.site_id) {
      setAnonSession(session);
    }
  }, []);

  const resetErrors = () => {
    setErrorStatus(null);
    setErrorMessage(null);
    setSuccessMessage(null);
  };

  const handleModeSwitch = (newMode: "login" | "register") => {
    setMode(newMode);
    resetErrors();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    resetErrors();

    // Client-side validations
    const trimmedEmail = email.trim().toLowerCase();
    if (!trimmedEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setErrorMessage("Please enter a valid email address.");
      return;
    }

    if (password.length < 8) {
      setErrorMessage("Password must be at least 8 characters.");
      return;
    }

    if (mode === "register" && password !== confirmPassword) {
      setErrorMessage("Passwords do not match. Please re-enter your password.");
      return;
    }

    setIsLoading(true);

    const shouldClaim = claimWorkspace && anonSession && anonSession.site_id && anonSession.access_token;

    try {
      if (mode === "register") {
        const res = await registerUser({
          email: trimmedEmail,
          password,
          full_name: fullName.trim() || undefined,
          claim_site_id: shouldClaim ? anonSession.site_id : undefined,
          claim_anonymous_token: shouldClaim ? anonSession.access_token : undefined,
        });

        const claimedNotice = res.claimed_site_id
          ? " Your sandbox workspace has been permanently attached to your account."
          : "";
        setSuccessMessage(`Account created successfully!${claimedNotice} Redirecting to your dashboard...`);
      } else {
        const res = await loginUser({
          email: trimmedEmail,
          password,
          claim_site_id: shouldClaim ? anonSession.site_id : undefined,
          claim_anonymous_token: shouldClaim ? anonSession.access_token : undefined,
        });

        const claimedNotice = res.claimed_site_id
          ? " Your sandbox workspace has been claimed."
          : "";
        setSuccessMessage(`Welcome back!${claimedNotice} Redirecting to your dashboard...`);
      }

      // Clear password from form state immediately
      setPassword("");
      setConfirmPassword("");

      // Smooth redirect
      setTimeout(() => {
        router.push("/dashboard");
      }, 1200);
    } catch (err: unknown) {
      const status = typeof err === "object" && err !== null && "status" in err
        ? Number((err as { status: unknown }).status)
        : null;
      setErrorStatus(status);

      const msg = err instanceof Error ? err.message : String(err || "Authentication failed.");
      setErrorMessage(msg);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="w-full max-w-md mx-auto">
      {/* Back to dashboard link */}
      <div className="mb-6">
        <Link
          href="/dashboard"
          className="inline-flex items-center gap-2 text-xs font-semibold text-slate-400 hover:text-amber-400 transition-colors"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Return to Dashboard (Guest Workspace)</span>
        </Link>
      </div>

      <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-gradient-to-b from-slate-900/90 to-slate-950 p-6 sm:p-8 shadow-2xl backdrop-blur-xl">
        {/* Glow ambient background accents */}
        <div className="absolute top-0 right-0 -mt-10 -mr-10 w-44 h-44 rounded-full bg-amber-500/10 blur-2xl pointer-events-none" />
        <div className="absolute bottom-0 left-0 -mb-10 -ml-10 w-44 h-44 rounded-full bg-blue-500/10 blur-2xl pointer-events-none" />

        {/* Header with SunSync Logo */}
        <div className="text-center space-y-2 mb-6">
          <div className="inline-flex w-11 h-11 rounded-xl bg-gradient-to-tr from-amber-500 to-amber-300 items-center justify-center text-slate-950 shadow-md shadow-amber-500/20 mb-1">
            <Sun className="w-6 h-6 fill-slate-950 stroke-slate-950" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white">
            {mode === "login" ? "Sign In to SunSync AI" : "Create Your Account"}
          </h1>
          <p className="text-xs text-slate-400">
            {mode === "login"
              ? "Access permanent industrial sites, solver history, and tariff configurations."
              : "Register to save machine schedules and prevent 31-day sandbox expiration."}
          </p>
        </div>

        {/* Tab Switcher */}
        <div className="grid grid-cols-2 p-1 mb-6 rounded-lg bg-slate-950/70 border border-slate-800 text-xs font-medium">
          <button
            type="button"
            onClick={() => handleModeSwitch("login")}
            className={`py-2 rounded-md transition-all ${
              mode === "login"
                ? "bg-amber-500 text-slate-950 font-bold shadow-sm"
                : "text-slate-400 hover:text-white"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => handleModeSwitch("register")}
            className={`py-2 rounded-md transition-all ${
              mode === "register"
                ? "bg-amber-500 text-slate-950 font-bold shadow-sm"
                : "text-slate-400 hover:text-white"
            }`}
          >
            Register
          </button>
        </div>

        {/* Already Logged In Notice */}
        {alreadyLoggedIn && (
          <div className="mb-5 p-3 rounded-lg bg-blue-950/40 border border-blue-800/50 text-xs text-blue-200 flex items-start gap-2.5">
            <ShieldCheck className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
            <div className="space-y-1">
              <span className="font-semibold text-blue-300">You are currently signed in.</span>
              <p className="text-slate-300 text-[11px]">
                Submitting this form will sign you into another account and update your active session.
              </p>
            </div>
          </div>
        )}

        {/* Error Messages */}
        {errorMessage && (
          <div className="mb-5">
            {errorStatus === 503 ? (
              <div
                role="alert"
                className="p-3.5 rounded-lg bg-amber-950/60 border border-amber-600/50 text-amber-200 text-xs space-y-2 animate-in fade-in-50"
              >
                <div className="flex items-center gap-2 font-semibold text-amber-300">
                  <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
                  <span>Permanent Authentication Temporarily Unavailable</span>
                </div>
                <p className="text-slate-300 text-[11px] leading-relaxed">
                  {errorMessage}
                </p>
                <p className="text-amber-200/90 text-[11px]">
                  <strong>Guest Mode Active:</strong> Your anonymous workspace, machine configurations, and optimization models remain fully functional without signing in.
                </p>
                <div className="pt-1">
                  <Link
                    href="/dashboard"
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-amber-400 hover:text-amber-300 underline"
                  >
                    Continue in Guest Workspace &rarr;
                  </Link>
                </div>
              </div>
            ) : (
              <div
                role="alert"
                className="p-3 rounded-lg bg-rose-950/60 border border-rose-800/60 text-rose-300 text-xs flex items-start gap-2 animate-in fade-in-50"
              >
                <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                <div className="space-y-0.5">
                  <span className="font-semibold">Authentication Error</span>
                  <p className="text-rose-200 text-[11px]">{errorMessage}</p>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Success Message */}
        {successMessage && (
          <div
            role="status"
            className="mb-5 p-3.5 rounded-lg bg-emerald-950/60 border border-emerald-700/60 text-emerald-200 text-xs flex items-start gap-2.5 animate-in fade-in-50"
          >
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
            <div className="space-y-0.5">
              <span className="font-semibold text-emerald-300">Success</span>
              <p className="text-emerald-200 text-[11px]">{successMessage}</p>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Full Name (Registration only) */}
          {mode === "register" && (
            <div className="space-y-1.5">
              <label htmlFor="auth-fullname" className="block text-xs font-medium text-slate-300">
                Full Name / Organization <span className="text-slate-500">(Optional)</span>
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-500">
                  <User className="w-4 h-4" />
                </div>
                <input
                  id="auth-fullname"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="e.g. Precision Engineering Ltd"
                  disabled={isLoading}
                  autoComplete="name"
                  className="w-full pl-9 pr-3 py-2 bg-slate-950/80 border border-slate-800 rounded-lg text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-amber-500/40 focus:border-amber-500 transition-colors"
                />
              </div>
            </div>
          )}

          {/* Email Address */}
          <div className="space-y-1.5">
            <label htmlFor="auth-email" className="block text-xs font-medium text-slate-300">
              Email Address <span className="text-rose-400">*</span>
            </label>
            <div className="relative">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-500">
                <Mail className="w-4 h-4" />
              </div>
              <input
                id="auth-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="engineer@plant.com"
                required
                disabled={isLoading}
                autoComplete="email"
                className="w-full pl-9 pr-3 py-2 bg-slate-950/80 border border-slate-800 rounded-lg text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-amber-500/40 focus:border-amber-500 transition-colors"
              />
            </div>
          </div>

          {/* Password */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label htmlFor="auth-password" className="block text-xs font-medium text-slate-300">
                Password <span className="text-rose-400">*</span>
              </label>
              <span className="text-[10px] text-slate-500">At least 8 characters</span>
            </div>
            <div className="relative">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-500">
                <Lock className="w-4 h-4" />
              </div>
              <input
                id="auth-password"
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
                minLength={8}
                disabled={isLoading}
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                className="w-full pl-9 pr-10 py-2 bg-slate-950/80 border border-slate-800 rounded-lg text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-amber-500/40 focus:border-amber-500 transition-colors"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-500 hover:text-slate-300 focus:outline-none"
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>

          {/* Confirm Password (Registration only) */}
          {mode === "register" && (
            <div className="space-y-1.5">
              <label htmlFor="auth-confirm-password" className="block text-xs font-medium text-slate-300">
                Confirm Password <span className="text-rose-400">*</span>
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-500">
                  <Lock className="w-4 h-4" />
                </div>
                <input
                  id="auth-confirm-password"
                  type={showConfirmPassword ? "text" : "password"}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="••••••••"
                  required
                  minLength={8}
                  disabled={isLoading}
                  autoComplete="new-password"
                  className="w-full pl-9 pr-10 py-2 bg-slate-950/80 border border-slate-800 rounded-lg text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-amber-500/40 focus:border-amber-500 transition-colors"
                />
                <button
                  type="button"
                  onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                  aria-label={showConfirmPassword ? "Hide confirmation password" : "Show confirmation password"}
                  className="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-500 hover:text-slate-300 focus:outline-none"
                >
                  {showConfirmPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
          )}

          {/* Anonymous Workspace Claiming Option */}
          {anonSession && anonSession.site_id && (
            <div className="p-3.5 rounded-lg bg-slate-950/90 border border-slate-800/80 space-y-2.5">
              <div className="flex items-start gap-2.5">
                <input
                  id="claim-workspace-checkbox"
                  type="checkbox"
                  checked={claimWorkspace}
                  onChange={(e) => setClaimWorkspace(e.target.checked)}
                  disabled={isLoading}
                  className="mt-0.5 w-4 h-4 rounded border-slate-700 bg-slate-900 text-amber-500 focus:ring-amber-400 focus:ring-offset-slate-950"
                />
                <label htmlFor="claim-workspace-checkbox" className="text-xs text-slate-300 cursor-pointer select-none">
                  <span className="font-semibold text-white flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-amber-400" />
                    Claim Active Guest Workspace
                  </span>
                  <span className="block text-[11px] text-slate-400 mt-0.5">
                    Site UUID: <code className="text-amber-300/80 font-mono text-[10px]">{anonSession.site_id.substring(0, 13)}...</code>
                  </span>
                  <span className="block text-[11px] text-slate-400 mt-0.5">
                    Attaches your configured machines, tariff rates, and optimization runs to your permanent account.
                  </span>
                </label>
              </div>
            </div>
          )}

          {/* Submit Button */}
          <button
            type="submit"
            disabled={isLoading}
            className="w-full mt-2 py-2.5 px-4 rounded-lg bg-gradient-to-r from-amber-500 to-amber-400 text-slate-950 font-bold text-sm hover:from-amber-400 hover:to-amber-300 focus:outline-none focus:ring-2 focus:ring-amber-400/50 transition-all shadow-md shadow-amber-500/20 disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
          >
            {isLoading ? (
              <>
                <RefreshCw className="w-4 h-4 animate-spin text-slate-950" />
                <span>{mode === "login" ? "Signing In..." : "Creating Account..."}</span>
              </>
            ) : (
              <span>{mode === "login" ? "Sign In" : "Create Permanent Account"}</span>
            )}
          </button>
        </form>

        {/* Footer Note */}
        <div className="mt-6 pt-5 border-t border-slate-800/80 text-center space-y-2">
          <p className="text-xs text-slate-400">
            {mode === "login" ? (
              <>
                Don&apos;t have an account yet?{" "}
                <button
                  type="button"
                  onClick={() => handleModeSwitch("register")}
                  className="font-semibold text-amber-400 hover:text-amber-300 underline"
                >
                  Create one now
                </button>
              </>
            ) : (
              <>
                Already have an account?{" "}
                <button
                  type="button"
                  onClick={() => handleModeSwitch("login")}
                  className="font-semibold text-amber-400 hover:text-amber-300 underline"
                >
                  Sign In
                </button>
              </>
            )}
          </p>

          <div>
            <Link
              href="/dashboard"
              className="text-[11px] text-slate-500 hover:text-slate-300 transition-colors"
            >
              Continue testing in Anonymous Sandbox Mode &rarr;
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
