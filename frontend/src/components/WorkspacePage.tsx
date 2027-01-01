"use client";

import { useEffect, useState, type ComponentType } from "react";
import WorkspaceSkeleton from "./WorkspaceSkeleton";

export default function WorkspacePage() {
  // The workspace reads browser storage and cannot be rendered on the server.
  const [Workspace, setWorkspace] = useState<ComponentType | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    import("../screens/AuthenticatedWorkspace").then(
      ({ default: Screen }) => {
        if (active) setWorkspace(() => Screen);
      },
      () => {
        if (active) setFailed(true);
      },
    );
    return () => {
      active = false;
    };
  }, []);
  if (failed)
    return <button onClick={() => location.reload()}>Tải lại trang</button>;
  return Workspace ? <Workspace /> : <WorkspaceSkeleton />;
}
