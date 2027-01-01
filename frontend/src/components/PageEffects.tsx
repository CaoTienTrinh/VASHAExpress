"use client";

import { useLayoutEffect, useRef } from "react";

export default function PageEffects({
  assistant = true,
}: {
  assistant?: boolean;
}) {
  const initialized = useRef(false);
  useLayoutEffect(() => {
    if (initialized.current) return;
    initialized.current = true;
    void import("../utils/preferences").then(({ initializePreferences }) => {
      initializePreferences();
      if (assistant)
        void import("../utils/mascot").then(({ initializeMascot }) =>
          initializeMascot(),
        );
      if (location.hash)
        document.getElementById(location.hash.slice(1))?.scrollIntoView();
    });
  }, [assistant]);
  return null;
}
