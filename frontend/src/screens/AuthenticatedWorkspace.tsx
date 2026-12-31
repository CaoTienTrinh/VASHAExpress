import "../utils/preferences";
import { useEffect, useState } from "react";
import { accounts, type Account, message } from "../services/accounts";
import Workspace from "./Workspace";
import PageEffects from "../components/PageEffects";
import WorkspaceSkeleton from "../components/WorkspaceSkeleton";

export default function AuthenticatedWorkspace() {
  const [user, setUser] = useState<Account>();
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    const verify = () =>
      accounts
        .current()
        .then((next) => {
          if (!live) return;
          if (next.change) return location.replace("/login.html?change=1");
          const expected =
            next.role === "ADMIN" ? "/vasha-admin.html" : "/vasha-user.html";
          if (location.pathname !== expected)
            return location.replace(expected + location.search + location.hash);
          setUser(next);
          setError("");
        })
        .catch((e) => {
          if (live) setError(message(e));
        });
    void verify();
    const restore = (event: PageTransitionEvent) => {
      if (event.persisted) void verify();
    };
    window.addEventListener("pageshow", restore);
    return () => {
      live = false;
      window.removeEventListener("pageshow", restore);
    };
  }, []);
  if (error)
    return (
      <p role="alert">
        {error} <button onClick={() => location.reload()}>Thử lại</button>
      </p>
    );
  if (!user) return <WorkspaceSkeleton />;
  return (
    <>
      <Workspace key={user.id + user.role} user={user} />
      <PageEffects />
    </>
  );
}
