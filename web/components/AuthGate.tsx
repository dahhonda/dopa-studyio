"use client";

import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { StatusMessage } from "@/components/StatusMessage";
import { backend } from "@/lib/backend";

type State = "checking" | "signed-out" | "signed-in";

/** サインインしていなければサインインのフォームを出す。新規登録は閉じてある（amplify.jsonc）。 */
export function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>("checking");

  useEffect(() => {
    backend()
      .auth.getSession()
      .then(({ data }) => setState(data?.session ? "signed-in" : "signed-out"));
  }, []);

  if (state === "checking") {
    return <StatusMessage>サインインを確認しています…</StatusMessage>;
  }
  if (state === "signed-out") {
    return <SignInForm onSignedIn={() => setState("signed-in")} />;
  }
  return <>{children}</>;
}

function SignInForm({ onSignedIn }: { onSignedIn: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const { error } = await backend().auth.signIn.email({ email, password });
    setBusy(false);
    if (error) {
      console.error(error);
      setError("サインインできませんでした。メールアドレスとパスワードを確かめてください。");
      return;
    }
    onSignedIn();
  }

  return (
    <form onSubmit={submit} className="mx-auto mt-24 flex w-full max-w-sm flex-col gap-3 px-6">
      <h1 className="mb-4 text-center text-xl font-bold">Dopa Studyio</h1>
      <input
        type="email"
        autoComplete="username"
        placeholder="メールアドレス"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        className="rounded-lg border border-zinc-300 px-3 py-2 dark:border-zinc-700 dark:bg-zinc-900"
        required
      />
      <input
        type="password"
        autoComplete="current-password"
        placeholder="パスワード"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        className="rounded-lg border border-zinc-300 px-3 py-2 dark:border-zinc-700 dark:bg-zinc-900"
        required
      />
      {error && <p className="text-sm text-red-600">{error}</p>}
      <button
        type="submit"
        disabled={busy}
        className="rounded-full bg-sky-500 py-2 font-bold text-white disabled:opacity-50"
      >
        サインイン
      </button>
    </form>
  );
}
