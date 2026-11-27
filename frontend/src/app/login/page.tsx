import type { Metadata } from "next";
import { AuthCard } from "@/components/auth-card";

export const metadata: Metadata = {
  title: "Sign In — SunSync AI",
  description: "Sign in to your permanent SunSync AI account to access industrial sites and optimization models.",
};

export default function LoginPage() {
  return (
    <div className="py-6 sm:py-10">
      <AuthCard initialMode="login" />
    </div>
  );
}
