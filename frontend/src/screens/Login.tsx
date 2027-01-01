"use client";

import { useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { flushSync } from "react-dom";
import {
  accounts,
  message,
  ApiError,
  type Account,
} from "../services/accounts";
import { attachRider } from "../graphics/loginRider";
import "../styles/login.css";
type Screen = "login" | "forgot" | "change";
function openWorkspace(user: Account) {
  location.assign(
    user.role === "ADMIN" ? "/vasha-admin.html" : "/vasha-user.html",
  );
}
export default function Login({
  forgot,
  changed,
}: {
  forgot: boolean;
  changed: boolean;
}) {
  const [session, setSession] = useState<Account>();
  const [screen, setScreen] = useState<Screen>(forgot ? "forgot" : "login");
  const first = !!session?.change;
  const [visible, setVisible] = useState(false),
    [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [dark, setDark] = useState<boolean | null>(null);
  const rider = useRef<ReturnType<typeof attachRider> | null>(null);
  useLayoutEffect(() => {
    setDark(document.documentElement.dataset.theme === "dark");
    const api = attachRider();
    rider.current = api;
    return () => api.dispose();
  }, []);
  useLayoutEffect(() => {
    if (dark === null) return;
    document
      .querySelector("meta[name=theme-color]")
      ?.setAttribute(
        "content",
        getComputedStyle(document.body).getPropertyValue("--paper").trim(),
      );
    rider.current?.positionHeadlight();
  }, [dark]);
  function toggleTheme() {
    const theme = dark ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    setDark(!dark);
    try {
      localStorage.setItem("vasha-theme", theme);
    } catch {
      // The current page can still switch themes when storage is unavailable.
    }
  }
  function show(next: Screen) {
    rider.current?.move(next, () =>
      flushSync(() => {
        setError("");
        setScreen(next);
      }),
    );
    document
      .querySelector<HTMLElement>(
        next === "forgot"
          ? "#back-to-login"
          : next === "login"
            ? "#username"
            : "#change-form label:not([hidden]) input",
      )
      ?.focus();
  }
  useLayoutEffect(() => {
    if (new URLSearchParams(location.search).get("change") !== "1") return;
    let active = true;
    setBusy(true);
    accounts
      .current()
      .then((user) => {
        if (active) {
          setSession(user);
          show("change");
        }
      })
      .catch((e) => {
        if (active) setError(message(e));
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, []);
  async function cancel() {
    if (session && !first) return openWorkspace(session);
    try {
      await accounts.signOut();
    } catch (e) {
      return setError(message(e));
    }
    setSession(undefined);
    document.querySelector<HTMLFormElement>("#change-form")?.reset();
    show("login");
  }
  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const data = new FormData(event.currentTarget);
    const username = String(data.get("username")).trim(),
      password = String(data.get("password"));
    setBusy(true);
    try {
      const user = await accounts.signIn(username, password);
      document.querySelector<HTMLFormElement>("#login-form")?.reset();
      setSession(user);
      if (user.change) show("change");
      else openWorkspace(user);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  async function change(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !session) return;
    const data = new FormData(event.currentTarget),
      password = String(data.get("new_password"));
    if (password !== data.get("confirm_password"))
      return setError("Hai mật khẩu mới chưa khớp.");
    setBusy(true);
    try {
      await accounts.changePassword(
        String(data.get("current_password")),
        password,
      );
      location.replace("/login.html?changed=1");
    } catch (e) {
      if (e instanceof ApiError && e.status === 401)
        location.replace("/login.html");
      else setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <title>Đăng nhập · VASHA Express</title>
      <main
        data-screen={screen}
        className="login-panel"
        aria-labelledby="login-title"
        inert={dark === null}
      >
        <button
          className="theme-switch"
          id="theme-switch"
          type="button"
          onClick={toggleTheme}
          aria-pressed={dark ?? undefined}
          aria-label="Chuyển chế độ sáng hoặc tối"
        >
          <svg
            className="moon"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            aria-hidden="true"
          >
            <path d="M20.8 14.2a8.8 8.8 0 0 1-11-11 8.9 8.9 0 1 0 11 11Z" />
          </svg>
          <svg
            className="sun"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            aria-hidden="true"
          >
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4m0-14.2-1.4 1.4M6.3 17.7l-1.4 1.4" />
          </svg>
          <span className="sun" aria-hidden="true">
            Sáng
          </span>
          <span className="moon" aria-hidden="true">
            Tối
          </span>
        </button>
        <div className="illustration">
          <div className="wheel-dust" aria-hidden="true"></div>
          <div className="mascot">
            <img
              className="login-rider"
              src="/vasha-home/assets/homepage/courier-ride.webp"
              width="416"
              height="512"
              alt="Nhân vật VASHA lái xe giao hàng"
              fetchPriority="high"
            />
            <canvas
              className="hero-ride"
              data-rider-only
              aria-hidden="true"
            ></canvas>
          </div>
        </div>
        <div className="headlight" id="headlight" aria-hidden="true">
          <div className="beam-edge">
            <div className="beam"></div>
          </div>
          <div className="lamp-glow"></div>
        </div>
        <div className="login-content">
          <div className="heading">
            <img
              className="brand-mark"
              src="/assets/vasha-logo.svg"
              width="56"
              height="66"
              alt=""
            />
            <h1 id="login-title">
              {screen === "login" ? (
                <>
                  <small>Chào mừng đến</small>VASHA Express
                </>
              ) : (
                <>
                  <small>VASHA Express</small>
                  {screen === "forgot" ? "Quên mật khẩu" : "Đổi mật khẩu"}
                </>
              )}
            </h1>
          </div>

          <form
            id="login-form"
            method="post"
            hidden={screen !== "login"}
            onSubmit={login}
            onInput={() => setError("")}
          >
            <div className="credentials">
              <div className="field">
                <label htmlFor="username">Tên đăng nhập</label>
                <input
                  id="username"
                  name="username"
                  autoComplete="username"
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="password">Mật khẩu</label>
                <div className="password-field">
                  <input
                    id="password"
                    name="password"
                    type={visible ? "text" : "password"}
                    autoComplete="current-password"
                    required
                  />
                  <button
                    id="password-toggle"
                    type="button"
                    onClick={() => setVisible(!visible)}
                    aria-label={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                    aria-controls="password"
                    aria-pressed={visible}
                  >
                    <svg
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.65"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      aria-hidden="true"
                    >
                      <path d="M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6S2 12 2 12Z" />
                      <circle cx="12" cy="12" r="2.65" />
                    </svg>
                  </button>
                </div>
              </div>
            </div>
            <div className="consent">
              <span id="consent-text">
                Bằng cách đăng nhập, bạn đồng ý với{" "}
                <a href="/dieu-khoan.html" target="_blank" rel="noopener">
                  Điều khoản sử dụng
                </a>{" "}
                và{" "}
                <a href="/quyen-rieng-tu.html" target="_blank" rel="noopener">
                  Chính sách riêng tư
                </a>
                .
              </span>
            </div>
            <div className="login-actions">
              <button
                className="submit"
                aria-describedby="consent-text"
                type="submit"
                disabled={busy}
              >
                Đăng nhập
              </button>
              <button
                className="account-help"
                onClick={() => show("forgot")}
                id="account-help"
                type="button"
              >
                Quên mật khẩu?
              </button>
            </div>
            <p className="status" id="login-status" role="alert">
              {error || (changed && "Đã đổi mật khẩu. Vui lòng đăng nhập lại.")}
            </p>
          </form>
          <section
            id="recovery-screen"
            className="account-screen"
            hidden={screen !== "forgot"}
          >
            <p>
              Liên hệ quản trị viên để được hỗ trợ khôi phục quyền truy cập.
            </p>
            <button
              onClick={() => show("login")}
              id="back-to-login"
              className="account-help"
              type="button"
            >
              Về đăng nhập
            </button>
          </section>
          <form
            id="change-form"
            method="post"
            onSubmit={change}
            className="account-screen"
            hidden={screen !== "change"}
          >
            <p id="change-note">
              {first
                ? "Đặt mật khẩu riêng để hoàn tất lần đăng nhập đầu tiên. Dùng ít nhất 8 ký tự."
                : "Dùng ít nhất 8 ký tự và chọn mật khẩu khác với mật khẩu hiện tại."}
            </p>
            <label>
              Mật khẩu hiện tại
              <input
                required
                name="current_password"
                type="password"
                autoComplete="current-password"
              />
            </label>
            <label>
              Mật khẩu mới
              <input
                name="new_password"
                type="password"
                autoComplete="new-password"
                minLength={8}
                required
              />
            </label>
            <label>
              Nhập lại mật khẩu mới
              <input
                name="confirm_password"
                type="password"
                autoComplete="new-password"
                minLength={8}
                required
              />
            </label>
            <p className="status" id="change-status" role="alert">
              {error}
            </p>
            <div className="login-actions">
              <button className="submit" type="submit" disabled={busy}>
                Lưu mật khẩu
              </button>
              <button
                className="account-help"
                disabled={busy}
                onClick={cancel}
                id="cancel-change"
                type="button"
              >
                Quay lại
              </button>
            </div>
          </form>
        </div>
      </main>
    </>
  );
}
