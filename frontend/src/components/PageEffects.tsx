"use client";

import { useLayoutEffect, useRef } from "react";

export default function PageEffects({
  policy = false,
  assistant = true,
}: {
  policy?: boolean;
  assistant?: boolean;
}) {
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
      if (assistant)
        void import("../utils/mascot").then(({ initializeMascot }) =>
          initializeMascot(),
        );
      if (location.hash)
        document.getElementById(location.hash.slice(1))?.scrollIntoView();
    });
  }, [policy, assistant]);
  return null;
}
