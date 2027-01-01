"use client";
import { useActionState } from "react";
import { loginAction } from "@/server/admin-actions";

export function LoginForm() {
  const [state, run, busy] = useActionState(loginAction, {});
  return (
    <form action={run} className="mt-6 grid gap-5">
      <label><span className="mb-1 block font-medium">Логин</span><input name="login" className="field" autoComplete="username" autoCapitalize="none" required /></label>
      <label><span className="mb-1 block font-medium">Пароль</span><input name="password" type="password" className="field" autoComplete="current-password" required /></label>
      {state.error && <p role="alert" className="text-bad">{state.error}</p>}
      <button className="btn btn-wine" disabled={busy}>{busy ? "Проверяем…" : "Войти"}</button>
    </form>
  );
}
