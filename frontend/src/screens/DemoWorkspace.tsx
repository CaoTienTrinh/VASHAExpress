import "../utils/preferences";
import { useLayoutEffect } from "react";
import { accounts } from "../services/accounts";
import Workspace from "./Workspace";
import PageEffects from "../components/PageEffects";

export default function DemoWorkspace() {
  const user = accounts.current();
  const expected = !user
    ? "/login.html"
    : user.change
      ? "/login.html?change=1"
      : user.role === "ADMIN"
        ? "/vasha-admin.html"
        : "/vasha-user.html";
  const redirect = location.pathname !== expected;
  useLayoutEffect(() => {
    if (redirect)
      location.replace(
        expected +
          (user && !user.change ? location.search + location.hash : ""),
      );
  }, [expected, redirect, user]);
  if (!user || redirect) return null;
  return (
    <>
      <Workspace user={user} />
      <PageEffects />
    </>
  );
}
