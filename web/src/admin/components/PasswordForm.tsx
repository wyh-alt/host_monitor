import { useState, type FormEvent } from "react";
import { api } from "../../shared/api";
import { Field } from "../../shared/components";
import { errorMessage, useAuth, useToast } from "../lib/context";
import { Modal } from "./ui";

export function PasswordForm({
  onSuccess,
  onCancel,
  submitLabel = "修改密码"
}: {
  onSuccess?: () => void;
  onCancel?: () => void;
  submitLabel?: string;
}) {
  const { setMustChangePassword } = useAuth();
  const toast = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (loading) return;
    if (!current) {
      setError("请输入当前密码");
      return;
    }
    if (next.length < 8) {
      setError("新密码至少 8 位");
      return;
    }
    if (next !== confirm) {
      setError("两次输入的新密码不一致");
      return;
    }
    if (next === current) {
      setError("新密码不能与当前密码相同");
      return;
    }
    setLoading(true);
    setError("");
    try {
      await api.admin.changePassword(current, next);
      setMustChangePassword(false);
      setCurrent("");
      setNext("");
      setConfirm("");
      toast.push("管理员密码已更新", "ok");
      onSuccess?.();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <form className="password-form" onSubmit={submit}>
      <Field label="当前密码">
        <input
          className="input"
          type="password"
          value={current}
          autoComplete="current-password"
          onChange={(event) => {
            setCurrent(event.target.value);
            if (error) setError("");
          }}
          disabled={loading}
        />
      </Field>
      <Field label="新密码" hint="至少 8 位，建议使用字母、数字与符号的组合。">
        <input
          className="input"
          type="password"
          value={next}
          autoComplete="new-password"
          onChange={(event) => {
            setNext(event.target.value);
            if (error) setError("");
          }}
          disabled={loading}
        />
      </Field>
      <Field label="确认新密码">
        <input
          className="input"
          type="password"
          value={confirm}
          autoComplete="new-password"
          onChange={(event) => {
            setConfirm(event.target.value);
            if (error) setError("");
          }}
          disabled={loading}
        />
      </Field>
      {error ? (
        <div className="form-error" role="alert">
          {error}
        </div>
      ) : null}
      <div className="password-form__actions">
        {onCancel ? (
          <button type="button" className="btn" onClick={onCancel} disabled={loading}>
            取消
          </button>
        ) : null}
        <button type="submit" className="btn btn--primary" disabled={loading}>
          {loading ? "正在修改…" : submitLabel}
        </button>
      </div>
    </form>
  );
}

export function ChangePasswordDialog({ onClose }: { onClose: () => void }) {
  return (
    <Modal title="修改管理密码" width={520} onClose={onClose}>
      <p className="panel-desc">
        首次登录或怀疑口令泄露时，请在此更新管理员密码。修改成功后，其他已登录会话需要使用新密码重新登录。
      </p>
      <PasswordForm onSuccess={onClose} onCancel={onClose} submitLabel="确认修改" />
    </Modal>
  );
}
