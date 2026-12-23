// The TypeScript rules of CODING_STANDARDS.md that Oxlint has no built-in rule for.
const FUNCTIONS = new Set(["FunctionDeclaration", "FunctionExpression", "ArrowFunctionExpression"]);
const TYPES = new Set(["TSInterfaceDeclaration", "TSTypeAliasDeclaration"]);

const isImportOrType = (statement) =>
  statement.type === "ImportDeclaration" ||
  statement.type === "ExportAllDeclaration" ||
  Boolean(statement.directive) ||
  TYPES.has(statement.type) ||
  (statement.type === "ExportNamedDeclaration" && (!statement.declaration || TYPES.has(statement.declaration.type)));

const isInsideFunction = (node) => {
  for (let parent = node.parent; parent; parent = parent.parent) if (FUNCTIONS.has(parent.type)) return true;
  return false;
};

const typesAtTop = {
  create: (context) => {
    let firstCode = Infinity;
    const check = (node) => {
      if (isInsideFunction(node) || node.range[0] > firstCode) {
        context.report({ node, message: "Put types at the top of the file, after the imports, or in their own file." });
      }
    };
    return {
      Program: (program) => {
        firstCode = program.body.find((statement) => !isImportOrType(statement))?.range[0] ?? Infinity;
      },
      TSInterfaceDeclaration: check,
      TSTypeAliasDeclaration: check,
    };
  },
};

// func-style bans `function name() {}` but accepts `const name = function () {}`.
const noFunctionExpression = {
  create: (context) => ({
    FunctionExpression: (node) => {
      const isMethod =
        node.parent.type === "MethodDefinition" ||
        (node.parent.type === "Property" && (node.parent.method || node.parent.kind !== "init"));
      if (!isMethod && !node.generator) context.report({ node, message: "Use an arrow function." });
    },
  }),
};

const isCaughtError = (node) => {
  const param = node.parent?.type === "TSTypeAnnotation" ? node.parent.parent : null;
  const owner = param?.parent;
  if (owner?.type === "CatchClause") return true;
  const call = owner?.parent;
  return (
    FUNCTIONS.has(owner?.type) &&
    owner.params[0] === param &&
    call?.type === "CallExpression" &&
    call.callee.type === "MemberExpression" &&
    ((call.callee.property.name === "catch" && call.arguments[0] === owner) ||
      (call.callee.property.name === "then" && call.arguments[1] === owner))
  );
};

const noUnknown = {
  create: (context) => ({
    TSUnknownKeyword: (node) => {
      if (!isCaughtError(node)) {
        context.report({ node, message: "Give this a real type; for parsed JSON use Json from src/run/answerView.ts." });
      }
    },
  }),
};

export default {
  meta: { name: "house" },
  rules: { "types-at-top": typesAtTop, "no-function-expression": noFunctionExpression, "no-unknown": noUnknown },
};
