import PageEffects from "../../../components/PageEffects";
import Login from "../../../screens/Login";

export default async function LoginPage({
  searchParams,
}: PageProps<"/login.html">) {
  const params = await searchParams;
  return (
    <>
      <Login
        forgot={params.view === "forgot"}
        changed={params.changed !== undefined}
      />
      <PageEffects assistant={false} />
    </>
  );
}
