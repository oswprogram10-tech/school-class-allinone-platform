/**
 * Tiny JSON Schema checker for the ThinkGrow message schemas (no dependencies).
 *
 * It supports only the keywords the schema files use, and throws on any other
 * keyword so a schema can never silently ask for a check that is not done.
 * The app shell copies this file together with sdk/schema/v1/*.json.
 *
 * Supported: type, const, enum, properties, required, additionalProperties,
 * items, minItems, maxItems, uniqueItems, minLength, maxLength, pattern,
 * minimum, maximum, exclusiveMinimum, oneOf, and the custom `x-maxJsonBytes`
 * (UTF-8 length of JSON.stringify(value)).
 */

const ANNOTATIONS = new Set(['$schema', '$id', '$comment', 'title', 'description', 'examples', 'default']);
const KEYWORDS = new Set(['type', 'const', 'enum', 'properties', 'required', 'additionalProperties',
  'items', 'minItems', 'maxItems', 'uniqueItems', 'minLength', 'maxLength', 'pattern', 'minimum',
  'maximum', 'exclusiveMinimum', 'oneOf', 'x-maxJsonBytes']);

function typeOf(value) {
  if (value === null) return 'null';
  if (Array.isArray(value)) return 'array';
  if (typeof value === 'number') return Number.isInteger(value) ? 'integer' : 'number';
  return typeof value;
}

function matchesType(value, type) {
  const actual = typeOf(value);
  if (type === 'number') return actual === 'number' || actual === 'integer';
  return actual === type;
}

function jsonBytes(value) {
  const text = JSON.stringify(value);
  return text === undefined ? Infinity : new TextEncoder().encode(text).length;
}

function sameJson(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

/** Throw if the schema uses a keyword this checker does not implement. */
export function assertSupportedSchema(schema, path = '#') {
  if (schema === true || schema === false) return;
  if (!schema || typeof schema !== 'object' || Array.isArray(schema)) throw new Error(`${path}: schema must be an object`);
  for (const key of Object.keys(schema)) {
    if (!KEYWORDS.has(key) && !ANNOTATIONS.has(key)) throw new Error(`${path}: unsupported schema keyword "${key}"`);
  }
  if (schema.properties) {
    for (const [name, sub] of Object.entries(schema.properties)) assertSupportedSchema(sub, `${path}/properties/${name}`);
  }
  if (schema.additionalProperties && typeof schema.additionalProperties === 'object') {
    assertSupportedSchema(schema.additionalProperties, `${path}/additionalProperties`);
  }
  if (schema.items) assertSupportedSchema(schema.items, `${path}/items`);
  if (schema.oneOf) schema.oneOf.forEach((sub, i) => assertSupportedSchema(sub, `${path}/oneOf/${i}`));
}

/**
 * Validate `value` against `schema`. Returns a list of error strings (empty when valid).
 */
export function validate(schema, value, path = '$') {
  const errors = [];
  check(schema, value, path, errors);
  return errors;
}

function check(schema, value, path, errors) {
  if (schema === true) return;
  if (schema === false) { errors.push(`${path}: not allowed`); return; }
  const before = errors.length;

  if (schema.type !== undefined) {
    const types = Array.isArray(schema.type) ? schema.type : [schema.type];
    if (!types.some((t) => matchesType(value, t))) {
      errors.push(`${path}: expected ${types.join('|')}, got ${typeOf(value)}`);
      return;
    }
  }
  if ('const' in schema && !sameJson(schema.const, value)) errors.push(`${path}: must be ${JSON.stringify(schema.const)}`);
  if (schema.enum && !schema.enum.some((item) => sameJson(item, value))) {
    errors.push(`${path}: must be one of ${schema.enum.map((e) => JSON.stringify(e)).join(', ')}`);
  }

  if (typeof value === 'string') {
    const length = [...value].length;
    if (schema.minLength !== undefined && length < schema.minLength) errors.push(`${path}: shorter than ${schema.minLength}`);
    if (schema.maxLength !== undefined && length > schema.maxLength) errors.push(`${path}: longer than ${schema.maxLength}`);
    if (schema.pattern !== undefined && !new RegExp(schema.pattern, 'u').test(value)) errors.push(`${path}: does not match ${schema.pattern}`);
  }

  if (typeof value === 'number') {
    if (schema.minimum !== undefined && value < schema.minimum) errors.push(`${path}: less than ${schema.minimum}`);
    if (schema.exclusiveMinimum !== undefined && value <= schema.exclusiveMinimum) errors.push(`${path}: must be greater than ${schema.exclusiveMinimum}`);
    if (schema.maximum !== undefined && value > schema.maximum) errors.push(`${path}: greater than ${schema.maximum}`);
    if (!Number.isFinite(value)) errors.push(`${path}: must be finite`);
  }

  if (Array.isArray(value)) {
    if (schema.minItems !== undefined && value.length < schema.minItems) errors.push(`${path}: fewer than ${schema.minItems} items`);
    if (schema.maxItems !== undefined && value.length > schema.maxItems) errors.push(`${path}: more than ${schema.maxItems} items`);
    if (schema.uniqueItems && new Set(value.map((v) => JSON.stringify(v))).size !== value.length) errors.push(`${path}: items must be unique`);
    if (schema.items) value.forEach((item, i) => check(schema.items, item, `${path}[${i}]`, errors));
  }

  if (value && typeof value === 'object' && !Array.isArray(value)) {
    const props = schema.properties || {};
    for (const name of schema.required || []) {
      if (!Object.prototype.hasOwnProperty.call(value, name)) errors.push(`${path}.${name}: required`);
    }
    for (const [name, item] of Object.entries(value)) {
      if (Object.prototype.hasOwnProperty.call(props, name)) check(props[name], item, `${path}.${name}`, errors);
      else if (schema.additionalProperties === false) errors.push(`${path}.${name}: unknown property`);
      else if (schema.additionalProperties && typeof schema.additionalProperties === 'object') {
        check(schema.additionalProperties, item, `${path}.${name}`, errors);
      }
    }
  }

  if (schema.oneOf) {
    const passing = schema.oneOf.filter((sub) => validate(sub, value, path).length === 0).length;
    if (passing !== 1) errors.push(`${path}: must match exactly one allowed shape (matched ${passing})`);
  }

  if (schema['x-maxJsonBytes'] !== undefined && errors.length === before && jsonBytes(value) > schema['x-maxJsonBytes']) {
    errors.push(`${path}: larger than ${schema['x-maxJsonBytes']} bytes as JSON`);
  }
}
