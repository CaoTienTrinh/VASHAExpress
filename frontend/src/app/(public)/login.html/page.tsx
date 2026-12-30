"use client";

import dynamic from "next/dynamic";
import PageEffects from "../../../components/PageEffects";

const Login = dynamic(
  async () => {
    document.documentElement.dataset.displayDock = "off";
    const [, { default: LoginScreen }] = await Promise.all([
      import("../../../utils/preferences"),
      import("../../../screens/Login"),
    ]);
    return function DemoLogin() {
      return (
        <>
          <LoginScreen />
          <PageEffects assistant={false} />
        </>
      );
    };
  },
  { ssr: false },
);

export default function LoginPage() {
  return <Login />;
}
