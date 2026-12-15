# Spec: knowledge/components/aeion-packs.md
"""Declarative Aeion Packs (aeion-pack/v1) and embedded formula validation.

Pure Python stdlib (tomllib), fail-closed, local-only (O_NOFOLLOW component walk, <= 64 KiB).
Maps execution profiles ("human", "factory") to canonical packs under packs/<pack-id>/pack.toml
without breaking legacy clones that have not yet adopted packs/.
"""
from collections import deque
import hashlib
import os
from pathlib import Path
import re
import stat
import tomllib

PACK_SCHEMA = "aeion-pack/v1"
FORMULA_SCHEMA = "aeion-formula/v1"
MAX_FILE_BYTES = 65_536
ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?$")
PROFILE_TO_PACK = {"human": "human-dev", "factory": "autonomous-factory"}
VALID_SIGN_OFF_MODES = ("interactive", "headless")
VALID_TIERS = ("STANDARD", "CRITICAL")


class PackError(ValueError):
    """Fail-closed error raised whenever a pack or referenced formula is invalid."""


def _validate_rel_parts(rel_path, label):
    if not isinstance(rel_path, str) or not rel_path or rel_path.startswith("/") or "\\" in rel_path:
        raise PackError(f"{label}: invalid relative path {rel_path!r}")
    parts = rel_path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise PackError(f"{label}: path traversal or empty segment in {rel_path!r}")
    return parts


def _read_confined_bytes(base_dir, rel_parts, label):
    """Read a regular file strictly inside base_dir without following symlinks at any component."""
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    o_dir = getattr(os, "O_DIRECTORY", 0)
    try:
        base_fd = os.open(os.fspath(base_dir), os.O_RDONLY | o_dir | nofollow)
    except OSError as exc:
        raise PackError(f"{label}: cannot open base directory {base_dir}: {exc.strerror}") from None

    current_fd = base_fd
    try:
        for segment in rel_parts[:-1]:
            try:
                next_fd = os.open(segment, os.O_RDONLY | o_dir | nofollow, dir_fd=current_fd)
            except OSError as exc:
                raise PackError(f"{label}: refused directory segment {segment!r}: {exc.strerror}") from None
            os.close(current_fd)
            current_fd = next_fd
        try:
            file_fd = os.open(rel_parts[-1], os.O_RDONLY | nofollow, dir_fd=current_fd)
        except OSError as exc:
            raise PackError(f"{label}: refused file {rel_parts[-1]!r}: {exc.strerror}") from None
    finally:
        os.close(current_fd)

    try:
        st = os.fstat(file_fd)
        if not stat.S_ISREG(st.st_mode):
            raise PackError(f"{label}: target is not a regular file")
        if st.st_size > MAX_FILE_BYTES:
            raise PackError(f"{label}: exceeds {MAX_FILE_BYTES} bytes ({st.st_size})")
        with os.fdopen(file_fd, "rb") as stream:
            file_fd = -1
            data = stream.read(MAX_FILE_BYTES + 1)
    finally:
        if file_fd >= 0:
            os.close(file_fd)

    if len(data) > MAX_FILE_BYTES:
        raise PackError(f"{label}: exceeds {MAX_FILE_BYTES} bytes")
    return data


def _validate_formula_dag(raw_bytes, rel_name):
    try:
        doc = tomllib.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise PackError(f"formula {rel_name}: invalid TOML ({exc})") from None

    if doc.get("schema") != FORMULA_SCHEMA:
        raise PackError(f"formula {rel_name}: schema must be {FORMULA_SCHEMA!r}")
    fid = doc.get("id")
    if not isinstance(fid, str) or not ID_RE.fullmatch(fid):
        raise PackError(f"formula {rel_name}: invalid id {fid!r}")
    version = doc.get("version")
    if not isinstance(version, str) or not SEMVER_RE.fullmatch(version):
        raise PackError(f"formula {rel_name}: invalid version {version!r}")

    policy = doc.get("policy")
    if not isinstance(policy, dict) or policy.get("tier") not in VALID_TIERS:
        raise PackError(f"formula {rel_name}: policy.tier must be one of {VALID_TIERS}")
    tier = policy["tier"]

    steps = doc.get("steps")
    if not isinstance(steps, list) or not steps:
        raise PackError(f"formula {rel_name}: steps must be a non-empty list")

    by_id = {}
    for step in steps:
        if not isinstance(step, dict):
            raise PackError(f"formula {rel_name}: every step must be a table")
        sid = step.get("id")
        if not isinstance(sid, str) or not ID_RE.fullmatch(sid):
            raise PackError(f"formula {rel_name}: invalid step id {sid!r}")
        if sid in by_id:
            raise PackError(f"formula {rel_name}: duplicate step id {sid!r}")
        if step.get("kind") not in ("control", "work"):
            raise PackError(f"formula {rel_name}: step {sid!r} has invalid kind")
        needs = step.get("needs", [])
        if not isinstance(needs, list) or not all(isinstance(n, str) for n in needs):
            raise PackError(f"formula {rel_name}: step {sid!r} has invalid needs")
        by_id[sid] = step

    indegree = {sid: 0 for sid in by_id}
    edges = {sid: [] for sid in by_id}
    for sid, step in by_id.items():
        for dep in step.get("needs", []):
            if dep not in by_id:
                raise PackError(f"formula {rel_name}: step {sid!r} depends on unknown step {dep!r}")
            edges[dep].append(sid)
            indegree[sid] += 1

    queue = deque(sorted(sid for sid, deg in indegree.items() if deg == 0))
    visited = 0
    while queue:
        cur = queue.popleft()
        visited += 1
        for nxt in edges[cur]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    if visited != len(by_id):
        raise PackError(f"formula {rel_name}: dependency cycle detected")

    handlers = {s.get("handler") for s in steps if s.get("kind") == "control"}
    if "wait_ci_green" not in handlers or "check_sensitive_files" not in handlers:
        raise PackError(f"formula {rel_name}: missing mandatory control gate (wait_ci_green/check_sensitive_files)")

    has_codex = any(
        s.get("kind") == "work" and s.get("target") == "codex:gpt-6.2-sol" and s.get("read_only") is True
        for s in steps
    )
    if not has_codex:
        raise PackError(f"formula {rel_name}: missing read-only codex:gpt-6.2-sol review step")

    if tier == "CRITICAL":
        has_secops = any(
            s.get("kind") == "work"
            and s.get("target") == "secops-sentinel"
            and s.get("read_only") is True
            and s.get("tools") == "none"
            for s in steps
        )
        if not has_secops:
            raise PackError(f"formula {rel_name}: CRITICAL formula must include zero-tool secops-sentinel step")

    return {"id": fid, "version": version, "tier": tier, "steps": len(steps), "sha256": hashlib.sha256(raw_bytes).hexdigest()}


def _validate_roles(roles, pack_id):
    if roles is None:
        return {}
    if not isinstance(roles, dict):
        raise PackError(f"pack {pack_id}: [roles] must be a table")
    author = roles.get("author")
    if isinstance(author, dict):
        if author.get("can_push_main") is not False or author.get("can_merge") is not False:
            raise PackError(f"pack {pack_id}: roles.author must enforce can_push_main = false and can_merge = false")
    reviewer = roles.get("reviewer")
    if isinstance(reviewer, dict) and reviewer.get("read_only") is not True:
        raise PackError(f"pack {pack_id}: roles.reviewer must enforce read_only = true")
    sentinel = roles.get("secops_sentinel")
    if isinstance(sentinel, dict):
        if sentinel.get("read_only") is not True or sentinel.get("tools") != "none":
            raise PackError(f"pack {pack_id}: roles.secops_sentinel must enforce read_only = true and tools = 'none'")
    return roles


def load_pack(root, pack_id):
    """Load, strictly validate, and fingerprint packs/<pack_id>/pack.toml inside root."""
    if not isinstance(pack_id, str) or not ID_RE.fullmatch(pack_id):
        raise PackError(f"invalid pack id {pack_id!r}")
    root_path = Path(root)
    packs_dir = root_path / "packs"
    raw = _read_confined_bytes(packs_dir, [pack_id, "pack.toml"], f"packs/{pack_id}/pack.toml")
    try:
        doc = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise PackError(f"pack {pack_id}: invalid TOML ({exc})") from None

    if doc.get("schema") != PACK_SCHEMA:
        raise PackError(f"pack {pack_id}: schema must be {PACK_SCHEMA!r}")
    if doc.get("id") != pack_id:
        raise PackError(f"pack {pack_id}: id {doc.get('id')!r} does not match directory name")
    version = doc.get("version")
    if not isinstance(version, str) or not SEMVER_RE.fullmatch(version):
        raise PackError(f"pack {pack_id}: invalid version {version!r}")

    alias = doc.get("profile_alias")
    if alias is not None and alias not in PROFILE_TO_PACK:
        raise PackError(f"pack {pack_id}: unsupported profile_alias {alias!r}")

    skills = doc.get("skills")
    if not isinstance(skills, dict):
        raise PackError(f"pack {pack_id}: [skills] section is required")
    include = skills.get("include", [])
    exclude = skills.get("exclude", [])
    if not isinstance(include, list) or not all(isinstance(s, str) and ID_RE.fullmatch(s) for s in include):
        raise PackError(f"pack {pack_id}: skills.include must be a list of skill names")
    if not isinstance(exclude, list) or not all(isinstance(s, str) and ID_RE.fullmatch(s) for s in exclude):
        raise PackError(f"pack {pack_id}: skills.exclude must be a list of skill names")
    overlap = sorted(set(include) & set(exclude))
    if overlap:
        raise PackError(f"pack {pack_id}: skills listed in both include and exclude: {', '.join(overlap)}")

    sign_off = doc.get("sign_off")
    if not isinstance(sign_off, dict) or sign_off.get("mode") not in VALID_SIGN_OFF_MODES:
        raise PackError(f"pack {pack_id}: sign_off.mode must be one of {VALID_SIGN_OFF_MODES}")
    if not isinstance(sign_off.get("per_session_receipt"), bool):
        raise PackError(f"pack {pack_id}: sign_off.per_session_receipt must be a boolean")

    checks = doc.get("checks", {})
    if not isinstance(checks, dict):
        raise PackError(f"pack {pack_id}: [checks] must be a table")
    req_checks = checks.get("required", [])
    if not isinstance(req_checks, list) or not all(isinstance(c, str) for c in req_checks):
        raise PackError(f"pack {pack_id}: checks.required must be a list of relative paths")
    for chk in req_checks:
        _validate_rel_parts(chk, f"pack {pack_id} check")

    roles = _validate_roles(doc.get("roles"), pack_id)

    formulas_cfg = doc.get("formulas", {})
    if not isinstance(formulas_cfg, dict):
        raise PackError(f"pack {pack_id}: [formulas] must be a table")
    digest = hashlib.sha256()
    digest.update(b"pack.toml\0" + raw)
    compiled_formulas = {}
    pack_dir = packs_dir / pack_id
    for fkey in sorted(formulas_cfg):
        rel = formulas_cfg[fkey]
        parts = _validate_rel_parts(rel, f"pack {pack_id} formula {fkey}")
        fbytes = _read_confined_bytes(pack_dir, parts, f"packs/{pack_id}/{rel}")
        compiled_formulas[fkey] = {"path": rel, **_validate_formula_dag(fbytes, f"packs/{pack_id}/{rel}")}
        digest.update(b"\0formula\0" + fkey.encode("utf-8") + b"\0" + rel.encode("utf-8") + b"\0" + fbytes)

    return {
        "schema": PACK_SCHEMA,
        "id": pack_id,
        "version": version,
        "profile_alias": alias,
        "description": str(doc.get("description", "")),
        "skills": {"include": list(include), "exclude": list(exclude)},
        "sign_off": {"mode": sign_off["mode"], "per_session_receipt": sign_off["per_session_receipt"]},
        "formulas": compiled_formulas,
        "roles": roles,
        "checks": {"required": list(req_checks)},
        "pack_sha256": digest.hexdigest(),
        "path": f"packs/{pack_id}/pack.toml",
    }


def discover_packs(root):
    """Return sorted pack directory names under root/packs, refusing symlinks."""
    packs_dir = Path(root) / "packs"
    if not packs_dir.exists() and not packs_dir.is_symlink():
        return []
    if packs_dir.is_symlink() or not packs_dir.is_dir():
        raise PackError("packs/ must be a real directory, not a symlink")
    found = []
    for entry in sorted(packs_dir.iterdir(), key=lambda p: p.name):
        if entry.name.startswith("."):
            continue
        if entry.is_symlink():
            raise PackError(f"packs/{entry.name}: symlinks are forbidden")
        if entry.is_dir():
            found.append(entry.name)
    return found


def resolve_profile_pack(root, profile_name):
    """Resolve human/factory to its pack. Returns (pack_or_None, problem_or_None).

    Legacy repos without a packs/ directory return (None, None) for full backward compatibility.
    Corrupted or symlinked packs fail closed with (None, error_message).
    """
    pack_id = PROFILE_TO_PACK.get(profile_name)
    if not pack_id:
        return None, f"unknown profile {profile_name!r}"
    packs_dir = Path(root) / "packs"
    if not packs_dir.exists() and not packs_dir.is_symlink():
        return None, None
    try:
        return load_pack(root, pack_id), None
    except PackError as exc:
        return None, str(exc)


def validate_all_packs(root, check_repo_refs=True):
    """Validate every pack under root/packs and cross-check skills and required checks."""
    root_path = Path(root)
    names = discover_packs(root_path)
    if not names:
        raise PackError("no packs found under packs/")
    loaded = {}
    for name in names:
        loaded[name] = load_pack(root_path, name)
    for prof, canonical in PROFILE_TO_PACK.items():
        if canonical not in loaded:
            raise PackError(f"canonical pack {canonical!r} for profile {prof!r} is missing")

    if check_repo_refs:
        skills_dir = root_path / ".agents/skills"
        if skills_dir.is_dir():
            known_skills = {p.name for p in skills_dir.iterdir() if (p / "SKILL.md").is_file()}
            for name, pack in loaded.items():
                missing_skills = sorted((set(pack["skills"]["include"]) | set(pack["skills"]["exclude"])) - known_skills)
                if missing_skills:
                    raise PackError(f"pack {name}: unknown native skills: {', '.join(missing_skills)}")
        for name, pack in loaded.items():
            for chk in pack["checks"]["required"]:
                if not (root_path / chk).is_file():
                    raise PackError(f"pack {name}: required check missing: {chk}")
    return loaded
