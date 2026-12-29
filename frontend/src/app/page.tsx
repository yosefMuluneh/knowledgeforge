import AuthGate from "./auth-gate";
import WorkspaceClient from "./workspace-client";

export default function Home() {
  return <AuthGate><WorkspaceClient /></AuthGate>;
}
