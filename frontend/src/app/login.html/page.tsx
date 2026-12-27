"use client";

import dynamic from "next/dynamic";
import PageEffects from "../../components/PageEffects";

const Login = dynamic(
  async () => {
    document.documentElement.dataset.displayDock = "off";
    await import("../../utils/preferences");
    const { default: LoginScreen } = await import("../../screens/Login");
    return function DemoLogin() {
      return (
        <>
          <LoginScreen />
          <PageEffects />
        </>
      );
    };
  },
  { ssr: false },
);

export default function LoginPage() {
  return <Login />;
}
