import { useSession } from "../../contexts/Session";
import { useLayoutEffect, useRef } from "react";
import { openMap } from "./spatial";
import "../../styles/spatial.css";
export default function Map3D() {
  const { user } = useSession();
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const controller = new AbortController();
    const main = ref.current!;
    void openMap({ main, accountId: user.id, signal: controller.signal });
    return () => {
      controller.abort();
      main.replaceChildren();
    };
  }, [user.id]);
  return <div style={{ display: "contents" }} ref={ref} />;
}
