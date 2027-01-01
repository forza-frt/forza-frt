import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { LoginForm } from "@/components/admin/login-form";
import { Logo } from "@/components/brand";
import { currentAdmin } from "@/server/auth";

export const metadata: Metadata = { title: "Вход в панель", robots: { index: false } };
export default async function LoginPage() {
  if (await currentAdmin()) redirect("/admin");
  return (
    <main className="grid min-h-dvh place-items-center bg-burgundy p-5">
      <div className="w-full max-w-sm bg-warm p-8">
        <Logo className="text-burgundy" />
        <h1 className="mt-8 text-4xl text-burgundy">Вход в панель</h1>
        <LoginForm />
      </div>
    </main>
  );
}
