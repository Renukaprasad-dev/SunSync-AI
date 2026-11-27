import type { Metadata } from "next";
import { AuthCard } from "@/components/auth-card";

export const metadata: Metadata = {
  title: "Register — SunSync AI",
  description: "Create a permanent SunSync AI account to save machine setups, tariffs, and optimization models.",
};

export default function RegisterPage() {
  return (
    <div className="py-6 sm:py-10">
      <AuthCard initialMode="register" />
    </div>
  );
}
