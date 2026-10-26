(function(root) {
  'use strict';
  const T = root.THREE;
  const MAGIC = 0x46546c67;
  const JSON_CHUNK = 0x4e4f534a;
  const BIN_CHUNK = 0x004e4942;
  const TYPES = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };
  const COMPONENTS = {
    5120: { bytes: 1, read: 'getInt8', Type: Int8Array },
    5121: { bytes: 1, read: 'getUint8', Type: Uint8Array },
    5122: { bytes: 2, read: 'getInt16', Type: Int16Array },
    5123: { bytes: 2, read: 'getUint16', Type: Uint16Array },
    5125: { bytes: 4, read: 'getUint32', Type: Uint32Array },
    5126: { bytes: 4, read: 'getFloat32', Type: Float32Array }
  };

  function fail(code) { throw Error('GLB_' + code); }

  function chunks(buffer) {
    if (!(buffer instanceof ArrayBuffer) || buffer.byteLength < 20) fail('HEADER');
    const data = new DataView(buffer);
    if (data.getUint32(0, true) !== MAGIC || data.getUint32(4, true) !== 2 || data.getUint32(8, true) !== buffer.byteLength) fail('HEADER');
    let offset = 12, json = null, binary = null;
    while (offset + 8 <= buffer.byteLength) {
      const length = data.getUint32(offset, true), type = data.getUint32(offset + 4, true);
      offset += 8;
      if (length > buffer.byteLength - offset) fail('CHUNK');
      if (type === JSON_CHUNK) json = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, offset, length)).replace(/\u0000+\s*$/, '').trim());
      else if (type === BIN_CHUNK) binary = buffer.slice(offset, offset + length);
      offset += length;
    }
    if (!json || json.asset?.version !== '2.0' || !binary || !Array.isArray(json.buffers) || json.buffers.length !== 1 || json.buffers[0].uri) fail('UNSUPPORTED');
    return { json, binary };
  }

  function readAccessor(json, binary, index) {
    const accessor = json.accessors?.[index], view = accessor && json.bufferViews?.[accessor.bufferView];
    if (!accessor || !view || view.buffer !== 0 || accessor.sparse) fail('ACCESSOR');
    const component = COMPONENTS[accessor.componentType], width = TYPES[accessor.type];
    if (!component || !width || !Number.isInteger(accessor.count) || accessor.count < 0) fail('ACCESSOR');
    const packed = component.bytes * width, stride = view.byteStride || packed;
    if (stride < packed) fail('STRIDE');
    const start = (view.byteOffset || 0) + (accessor.byteOffset || 0), end = start + Math.max(0, accessor.count - 1) * stride + packed;
    if (start < 0 || end > binary.byteLength) fail('BOUNDS');
    const data = new DataView(binary), values = new Float32Array(accessor.count * width);
    const normalized = accessor.normalized === true;
    for (let i = 0; i < accessor.count; i++) for (let c = 0; c < width; c++) {
      let value = data[component.read](start + i * stride + c * component.bytes, true);
      if (normalized) {
        if (accessor.componentType === 5120) value = Math.max(value / 127, -1);
        else if (accessor.componentType === 5121) value /= 255;
        else if (accessor.componentType === 5122) value = Math.max(value / 32767, -1);
        else if (accessor.componentType === 5123) value /= 65535;
        else if (accessor.componentType === 5125) value /= 4294967295;
      }
      values[i * width + c] = value;
    }
    return { values, count: accessor.count, width, accessor };
  }

  function indexArray(json, binary, index) {
    const result = readAccessor(json, binary, index), component = COMPONENTS[result.accessor.componentType];
    return new component.Type(result.values);
  }

  function materialFor(definition, vertexColors) {
    const pbr = definition?.pbrMetallicRoughness || {}, factor = pbr.baseColorFactor || [1, 1, 1, 1];
    if (pbr.baseColorTexture || pbr.metallicRoughnessTexture || definition?.normalTexture || definition?.occlusionTexture || definition?.emissiveTexture) fail('TEXTURE_UNSUPPORTED');
    const color = new T.Color().setRGB(factor[0], factor[1], factor[2]);
    const alphaMode = definition?.alphaMode || 'OPAQUE';
    const params = {
      color,
      vertexColors,
      metalness: pbr.metallicFactor ?? 1,
      roughness: pbr.roughnessFactor ?? 1,
      opacity: factor[3] ?? 1,
      transparent: alphaMode === 'BLEND',
      alphaTest: alphaMode === 'MASK' ? (definition.alphaCutoff ?? .5) : 0,
      depthWrite: alphaMode !== 'BLEND',
      side: definition?.doubleSided ? T.DoubleSide : T.FrontSide
    };
    if (definition?.extensions?.KHR_materials_unlit) return new T.MeshBasicMaterial(params);
    if (definition?.emissiveFactor) params.emissive = new T.Color().setRGB(...definition.emissiveFactor);
    return new T.MeshStandardMaterial(params);
  }

  function geometryFor(json, binary, primitive) {
    if ((primitive.mode ?? 4) !== 4 || primitive.attributes?.POSITION === undefined) fail('PRIMITIVE');
    const geometry = new T.BufferGeometry();
    for (const [source, target] of [['POSITION', 'position'], ['NORMAL', 'normal'], ['TEXCOORD_0', 'uv']]) {
      const index = primitive.attributes[source];
      if (index === undefined) continue;
      const attribute = readAccessor(json, binary, index);
      if (source === 'POSITION' && attribute.width !== 3) fail('POSITION');
      if (source === 'NORMAL' && attribute.width !== 3) fail('NORMAL');
      if (source === 'TEXCOORD_0' && attribute.width !== 2) fail('UV');
      geometry.setAttribute(target, new T.BufferAttribute(attribute.values, attribute.width));
    }
    let vertexColors = false;
    if (primitive.attributes.COLOR_0 !== undefined) {
      const color = readAccessor(json, binary, primitive.attributes.COLOR_0);
      if (color.width !== 3 && color.width !== 4) fail('COLOR');
      const rgb = color.width === 3 ? color.values : Float32Array.from({ length: color.count * 3 }, (_, i) => color.values[Math.floor(i / 3) * 4 + i % 3]);
      geometry.setAttribute('color', new T.BufferAttribute(rgb, 3));
      vertexColors = true;
    }
    if (primitive.indices !== undefined) geometry.setIndex(new T.BufferAttribute(indexArray(json, binary, primitive.indices), 1));
    geometry.computeBoundingSphere();
    return { geometry, vertexColors };
  }

  function parse(buffer) {
    if (!T) fail('THREE_MISSING');
    const { json, binary } = chunks(buffer), meshes = [];
    for (const definition of json.meshes || []) {
      const primitives = [];
      for (const primitive of definition.primitives || []) {
        const built = geometryFor(json, binary, primitive), material = materialFor(json.materials?.[primitive.material], built.vertexColors);
        primitives.push({ geometry: built.geometry, material });
      }
      meshes.push(primitives);
    }
    const sceneIndex = json.scene ?? 0, sceneDef = json.scenes?.[sceneIndex];
    if (!sceneDef) fail('SCENE');
    const scene = new T.Group(), parts = [];
    const makeNode = (index, ancestors = new Set()) => {
      const def = json.nodes?.[index];
      if (!def || ancestors.has(index)) fail('NODE');
      const node = new T.Group();
      node.name = def.name || 'node-' + index;
      if(def.extras)node.userData.gltfExtras=JSON.parse(JSON.stringify(def.extras));
      if (def.matrix) {
        node.matrix.fromArray(def.matrix);
        node.matrix.decompose(node.position, node.quaternion, node.scale);
        node.matrixAutoUpdate = false;
      } else {
        if (def.translation) node.position.fromArray(def.translation);
        if (def.rotation) node.quaternion.fromArray(def.rotation);
        if (def.scale) node.scale.fromArray(def.scale);
      }
      if (def.mesh !== undefined) for (const part of meshes[def.mesh] || []) {
        const mesh = new T.Mesh(part.geometry, part.material);
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        node.add(mesh);
        parts.push(mesh);
      }
      const next = new Set(ancestors); next.add(index);
      for (const child of def.children || []) node.add(makeNode(child, next));
      return node;
    };
    for (const index of sceneDef.nodes || []) scene.add(makeNode(index));
    scene.updateMatrixWorld(true);
    return { scene, meshes: parts, extras: json.asset.extras || {}, byteLength: buffer.byteLength };
  }

  function embeddedBuffer(url) {
    const encoded = root.EduWorldEmbeddedGLB?.[url];
    if (typeof encoded !== 'string') return null;
    const binary = atob(encoded), bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return bytes.buffer;
  }

  async function load(url, {signal} = {}) {
    const embedded = embeddedBuffer(url);
    if (embedded) return parse(embedded);
    const response = await fetch(url, { credentials: 'same-origin', ...(signal ? {signal} : {}) });
    if (!response.ok) fail('HTTP_' + response.status);
    return parse(await response.arrayBuffer());
  }

  root.EduGLBLoader = Object.freeze({ load, parse });
})(typeof globalThis !== 'undefined' ? globalThis : this);
