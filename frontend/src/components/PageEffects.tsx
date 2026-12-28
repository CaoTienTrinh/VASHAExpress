"use client";

import { useLayoutEffect, useRef } from "react";
import { initializeMascot } from "../utils/mascot";

export default function PageEffects({ policy = false }: { policy?: boolean }) {
  const initialized = useRef(false);
  useLayoutEffect(() => {
    if (initialized.current) return;
    initialized.current = true;
    if (policy) {
      document.body.className = "policy";
      document.body.id = "dau-trang";
      void import("../utils/policy");
    }
    void import("../utils/preferences").then(({ initializePreferences }) => {
      initializePreferences();
      initializeMascot();
      if (location.hash)
        document.getElementById(location.hash.slice(1))?.scrollIntoView();
    });
  }, [policy]);
  return null;
}
