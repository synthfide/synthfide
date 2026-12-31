// The owner of a server, as this project proved it. Only the checks in claim.ts make one; settle() and the ledger take
// nothing else, so a name or an id somebody merely sent cannot be recorded as the owner.
// 我们核实过的服务器主人。只有 claim.ts 的核实步骤能生成；settle() 和账本只收这一种，别人自称的名字或编号记不进去。
//
// Got a type error here? Do not build or cast the object: call one of the checks in claim.ts (checkFile, checkDns,
// checkGist, checkLogin) and use the id it returns when ok is true.
// 这里报类型错误时，不要自己拼或强转：调用 claim.ts 的核实函数，ok 为 true 时用它返回的 id。
export class VerifiedOwner {
  declare private readonly proved: true; // types only: an object with the same fields is not a VerifiedOwner

  private constructor(
    readonly kind: "github" | "domain",
    readonly owner_key: string,
    readonly repo_key: string,
    readonly repo_id: number | null,
    readonly owner_id: number | null,
    readonly evidence: string,
    readonly label: string,
  ) {}

  /** Whoever controls the listed repository, by the ids GitHub gave. */
  static ofRepository(r: { repo_id: number; owner_id: number; owner: string }, evidence: string): VerifiedOwner {
    const { repo_id, owner_id, owner } = r;
    return new VerifiedOwner("github", `github:${owner_id}`, `repo:${repo_id}`, repo_id, owner_id, evidence, owner);
  }
  /** The GitHub user an io.github.<user> namespace is named after; no repository is listed. */
  static ofNamespace(user: { id: number; login: string }, server: string, evidence: string): VerifiedOwner {
    return new VerifiedOwner("github", `github:${user.id}`, `server:${server}`, null, user.id, evidence, user.login);
  }
  /** Whoever controls the namespace's registrable domain. */
  static ofDomain(domain: string, evidence: string): VerifiedOwner {
    return new VerifiedOwner("domain", `domain:${domain}`, `domain:${domain}`, null, null, evidence, domain);
  }
  /** The same owner, with the proof first published for the claim. */
  withEvidence(evidence: string): VerifiedOwner {
    const { kind, owner_key, repo_key, repo_id, owner_id, label } = this;
    return new VerifiedOwner(kind, owner_key, repo_key, repo_id, owner_id, evidence, label);
  }
}
