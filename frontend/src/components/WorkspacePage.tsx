"use client";

import dynamic from "next/dynamic";

const DemoWorkspace = dynamic(() => import("../screens/DemoWorkspace"), {
  ssr: false,
});

export default function WorkspacePage() {
  return <DemoWorkspace />;
}
