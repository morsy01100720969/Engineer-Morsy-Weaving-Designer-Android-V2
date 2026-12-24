# -*- coding: utf-8 -*-
"""Real-time Panda3D mannequin & upholstery viewer with turntable & lighting modes."""
import sys
import math
import os
import json
import struct
import tempfile
import traceback

try:
    import panda3d_gltf
except Exception:
    panda3d_gltf = None

from panda3d.core import (
    loadPrcFileData, Vec4, AmbientLight, DirectionalLight,
    Texture, SamplerState, Filename, PNMImage, NodePath,
    Geom, GeomNode, GeomTriangles, GeomVertexData,
    GeomVertexFormat, GeomVertexWriter
)
from direct.showbase.ShowBase import ShowBase
from direct.task import Task

loadPrcFileData('', 'window-title Engineer Morsy - Real 3D Mannequin & Upholstery')
loadPrcFileData('', 'win-size 1024 720')
loadPrcFileData('', 'window-type onscreen')
loadPrcFileData('', 'framebuffer-multisample 0')
loadPrcFileData('', 'multisamples 0')
loadPrcFileData('', 'sync-video false')
loadPrcFileData('', 'audio-library-name null')
loadPrcFileData('', 'notify-level warning')
loadPrcFileData('', 'show-frame-rate-meter false')
loadPrcFileData('', 'basic-shaders-only true')
loadPrcFileData('', 'hardware-animated-vertices false')

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ERROR_LOG = os.path.join(APP_DIR, '3D_error.log')
MANNEQUINS_DIR = os.path.join(APP_DIR, 'assets', 'mannequins')
UPHOLSTERY_DIR = os.path.join(APP_DIR, 'assets', 'upholstery')


def log_message(message):
    try:
        with open(ERROR_LOG, 'a', encoding='utf-8') as log:
            log.write(str(message) + '\n')
            log.flush()
    except Exception:
        pass


def resolve_default_model():
    candidates = [
        os.path.join(MANNEQUINS_DIR, 'store-display-mannequin.glb'),
        os.path.join(MANNEQUINS_DIR, 'female-base-mesh-base_female.glb'),
        os.path.join(MANNEQUINS_DIR, 'torso-mannequin.glb'),
        os.path.join(UPHOLSTERY_DIR, 'modern-sofa.glb'),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return os.path.abspath(p)
    for folder in (MANNEQUINS_DIR, UPHOLSTERY_DIR):
        if os.path.isdir(folder):
            for fname in sorted(os.listdir(folder)):
                if fname.lower().endswith(('.glb', '.gltf', '.egg', '.bam')):
                    return os.path.abspath(os.path.join(folder, fname))
    return ''


def create_default_weave_texture():
    fd, out_path = tempfile.mkstemp(prefix='morsy_default_weave_', suffix='.png')
    os.close(fd)
    img = PNMImage(256, 256, 3)
    cell = 8
    for y in range(256):
        for x in range(256):
            gx = (x // cell) % 4
            gy = (y // cell) % 4
            warp_up = ((gx + gy) % 2 == 0)
            if warp_up:
                shade = 0.85 + 0.15 * math.sin(((x % cell) / float(cell)) * math.pi)
                r = min(1.0, 0.14 * shade)
                g = min(1.0, 0.36 * shade)
                b = min(1.0, 0.72 * shade)
            else:
                shade = 0.85 + 0.15 * math.sin(((y % cell) / float(cell)) * math.pi)
                r = min(1.0, 0.92 * shade)
                g = min(1.0, 0.94 * shade)
                b = min(1.0, 0.97 * shade)
            img.setXel(x, y, r, g, b)
    img.write(Filename.fromOsSpecific(os.path.abspath(out_path)))
    return os.path.abspath(out_path)


def _component_size_and_fmt(comp_type):
    mapping = {
        5120: (1, 'b'),
        5121: (1, 'B'),
        5122: (2, 'h'),
        5123: (2, 'H'),
        5125: (4, 'I'),
        5126: (4, 'f'),
    }
    return mapping.get(comp_type, (4, 'f'))


def _type_count(acc_type):
    counts = {
        'SCALAR': 1,
        'VEC2': 2,
        'VEC3': 3,
        'VEC4': 4,
        'MAT2': 4,
        'MAT3': 9,
        'MAT4': 16,
    }
    return counts.get(acc_type, 1)


def _read_accessor(gltf_json, bin_data, accessor_idx):
    acc = gltf_json['accessors'][accessor_idx]
    count = acc['count']
    num_comp = _type_count(acc['type'])
    comp_size, fmt_char = _component_size_and_fmt(acc['componentType'])
    elem_size = num_comp * comp_size

    bv_idx = acc.get('bufferView')
    byte_offset_acc = acc.get('byteOffset', 0)

    if bv_idx is not None:
        bv = gltf_json['bufferViews'][bv_idx]
        bv_offset = bv.get('byteOffset', 0)
        stride = bv.get('byteStride') or elem_size
        start = bv_offset + byte_offset_acc
    else:
        stride = elem_size
        start = byte_offset_acc

    unpack_single = struct.Struct('<' + (fmt_char * num_comp))
    values = []
    for i in range(count):
        pos = start + i * stride
        chunk = bin_data[pos:pos + elem_size]
        if len(chunk) < elem_size:
            break
        tup = unpack_single.unpack(chunk)
        values.append(tup[0] if num_comp == 1 else tup)
    return values


def _mat4_mul_vec3(m, v):
    x, y, z = v
    nx = m[0] * x + m[4] * y + m[8] * z + m[12]
    ny = m[1] * x + m[5] * y + m[9] * z + m[13]
    nz = m[2] * x + m[6] * y + m[10] * z + m[14]
    return (nx, ny, nz)


def _identity_mat4():
    return [
        1.0, 0.0, 0.0, 0.0,
        0.0, 1.0, 0.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    ]


def _mat4_multiply(a, b):
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            out[col * 4 + row] = (
                a[0 * 4 + row] * b[col * 4 + 0] +
                a[1 * 4 + row] * b[col * 4 + 1] +
                a[2 * 4 + row] * b[col * 4 + 2] +
                a[3 * 4 + row] * b[col * 4 + 3]
            )
    return out


def _quat_to_mat4(q):
    x, y, z, w = q
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return [
        1.0 - 2.0 * (yy + zz), 2.0 * (xy + wz),        2.0 * (xz - wy),        0.0,
        2.0 * (xy - wz),        1.0 - 2.0 * (xx + zz), 2.0 * (yz + wx),        0.0,
        2.0 * (xz + wy),        2.0 * (yz - wx),        1.0 - 2.0 * (xx + yy), 0.0,
        0.0,                    0.0,                    0.0,                    1.0,
    ]


def _node_local_mat4(node):
    if 'matrix' in node and len(node['matrix']) == 16:
        return [float(v) for v in node['matrix']]
    t = node.get('translation', [0.0, 0.0, 0.0])
    r = node.get('rotation', [0.0, 0.0, 0.0, 1.0])
    s = node.get('scale', [1.0, 1.0, 1.0])
    rot_m = _quat_to_mat4(r)
    scaled = [0.0] * 16
    for col in range(3):
        sc = s[col]
        for row in range(3):
            scaled[col * 4 + row] = rot_m[col * 4 + row] * sc
    scaled[15] = 1.0
    scaled[12] = t[0]
    scaled[13] = t[1]
    scaled[14] = t[2]
    return scaled


NON_GARMENT_KEYWORDS = (
    'head', 'face', 'skin', 'hair', 'eye', 'hand', 'arm', 'leg', 'foot', 'feet',
    'shoe', 'boot', 'body', 'neck', 'ear', 'mouth', 'lip', 'tooth', 'teeth',
    'button', 'zipper', 'buckle', 'sole', 'nail', 'brow', 'lash'
)

GARMENT_KEYWORDS = (
    'shirt', 'dress', 'coat', 'jacket', 'pant', 'trouser', 'skirt', 'suit',
    'cloth', 'garment', 'fabric', 'top', 'blouse', 'sweater', 'hoodie',
    'tshirt', 't-shirt', 'rugby', 'flannel', 'twill', 'rib', 'vest', 'robe', 'uniform'
)


def _is_garment_part(mat_name, mesh_name, node_name, total_primitives=1):
    combined = f"{mat_name or ''} {mesh_name or ''} {node_name or ''}".lower()
    if any(k in combined for k in NON_GARMENT_KEYWORDS):
        return False
    if any(k in combined for k in GARMENT_KEYWORDS):
        return True
    return total_primitives == 1


def _extract_embedded_texture(gltf_json, bin_data, tex_index, loader_obj):
    try:
        textures = gltf_json.get('textures', [])
        images = gltf_json.get('images', [])
        if tex_index is None or tex_index >= len(textures):
            return None
        tex_def = textures[tex_index]
        src_idx = tex_def.get('source')
        if src_idx is None:
            ext_webp = tex_def.get('extensions', {}).get('EXT_texture_webp', {})
            src_idx = ext_webp.get('source')
        if src_idx is None or src_idx >= len(images):
            return None

        img_def = images[src_idx]
        bv_idx = img_def.get('bufferView')
        if bv_idx is None:
            return None
        bv = gltf_json['bufferViews'][bv_idx]
        start = bv.get('byteOffset', 0)
        length = bv.get('byteLength', 0)
        img_bytes = bin_data[start:start + length]
        if not img_bytes:
            return None

        mime = (img_def.get('mimeType') or '').lower()
        suffix = '.webp' if 'webp' in mime else ('.png' if 'png' in mime else '.jpg')
        fd, tmp_path = tempfile.mkstemp(prefix='morsy_part_tex_', suffix=suffix)
        os.close(fd)
        with open(tmp_path, 'wb') as f:
            f.write(img_bytes)

        tex = loader_obj.loadTexture(Filename.fromOsSpecific(os.path.abspath(tmp_path)))
        try:
            os.remove(tmp_path)
        except Exception:
            pass
        if tex:
            tex.setWrapU(Texture.WM_repeat)
            tex.setWrapV(Texture.WM_repeat)
        return tex
    except Exception:
        return None


def load_glb_fallback_node(glb_path, repeat_factor=6.0, weave_texture=None, loader_obj=None):
    with open(glb_path, 'rb') as f:
        header = f.read(12)
        if len(header) < 12:
            return None
        magic, version, total_len = struct.unpack('<III', header)
        if magic != 0x46546C67:
            return None

        gltf_json = None
        bin_data = b''
        while f.tell() < total_len:
            ch_hdr = f.read(8)
            if len(ch_hdr) < 8:
                break
            ch_len, ch_type = struct.unpack('<II', ch_hdr)
            ch_payload = f.read(ch_len)
            if ch_type == 0x4E4F534A:
                gltf_json = json.loads(ch_payload.decode('utf-8', errors='replace'))
            elif ch_type == 0x004E4942:
                bin_data = ch_payload

    if not gltf_json or not gltf_json.get('meshes'):
        return None

    nodes = gltf_json.get('nodes', [])
    materials = gltf_json.get('materials', [])
    mesh_transforms = {}

    def walk_node(n_idx, parent_mat):
        node = nodes[n_idx]
        world_m = _mat4_multiply(parent_mat, _node_local_mat4(node))
        if 'mesh' in node:
            mesh_transforms.setdefault(node['mesh'], []).append((world_m, node.get('name', '')))
        for ch_idx in node.get('children', []):
            walk_node(ch_idx, world_m)

    scenes = gltf_json.get('scenes', [])
    roots = scenes[gltf_json.get('scene', 0)].get('nodes', []) if scenes else list(range(len(nodes)))
    for r_idx in roots:
        if 0 <= r_idx < len(nodes):
            walk_node(r_idx, _identity_mat4())

    root_np = NodePath('glb-fallback-root')
    fmt = GeomVertexFormat.getV3n3t2()
    rep = max(1.0, float(repeat_factor or 6.0))
    total_prims = sum(len(m.get('primitives', [])) for m in gltf_json['meshes'])
    embedded_tex_cache = {}

    for m_idx, mesh in enumerate(gltf_json['meshes']):
        mesh_name = mesh.get('name', '')
        transforms = mesh_transforms.get(m_idx, [(_identity_mat4(), '')])
        for t_idx, (w_mat, node_name) in enumerate(transforms):
            for p_idx, prim in enumerate(mesh.get('primitives', [])):
                mode = prim.get('mode', 4)
                if mode not in (4,):
                    continue
                attrs = prim.get('attributes', {})
                if 'POSITION' not in attrs:
                    continue

                mat_idx = prim.get('material')
                mat_def = materials[mat_idx] if (mat_idx is not None and mat_idx < len(materials)) else {}
                mat_name = mat_def.get('name', '')
                is_garment = _is_garment_part(mat_name, mesh_name, node_name, total_prims)

                positions = _read_accessor(gltf_json, bin_data, attrs['POSITION'])
                if not positions:
                    continue

                normals = _read_accessor(gltf_json, bin_data, attrs['NORMAL']) if 'NORMAL' in attrs else None
                texcoords = _read_accessor(gltf_json, bin_data, attrs['TEXCOORD_0']) if 'TEXCOORD_0' in attrs else None

                if 'indices' in prim:
                    raw_indices = _read_accessor(gltf_json, bin_data, prim['indices'])
                    tri_indices = []
                    for k in range(0, len(raw_indices) - 2, 3):
                        tri_indices.append((int(raw_indices[k]), int(raw_indices[k + 1]), int(raw_indices[k + 2])))
                else:
                    tri_indices = []
                    for k in range(0, len(positions) - 2, 3):
                        tri_indices.append((k, k + 1, k + 2))

                if not tri_indices:
                    continue

                transformed_pts = []
                min_z = 1e9
                max_z = -1e9
                for pos in positions:
                    wx, wy, wz = _mat4_mul_vec3(w_mat, pos)
                    px, py, pz = wx, -wz, wy
                    transformed_pts.append((px, py, pz))
                    if pz < min_z:
                        min_z = pz
                    if pz > max_z:
                        max_z = pz
                span_z = max(max_z - min_z, 1e-4)

                vdata = GeomVertexData(f'prim_{m_idx}_{p_idx}', fmt, Geom.UH_static)
                vdata.setNumRows(len(transformed_pts))
                vw = GeomVertexWriter(vdata, 'vertex')
                nw = GeomVertexWriter(vdata, 'normal')
                tw = GeomVertexWriter(vdata, 'texcoord')

                uv_scale = rep if is_garment else 1.0

                for idx_v, (px, py, pz) in enumerate(transformed_pts):
                    vw.addData3f(px, py, pz)

                    if normals and idx_v < len(normals):
                        nx, ny, nz = normals[idx_v]
                        l2 = nx * nx + ny * ny + nz * nz
                        inv_l = (1.0 / math.sqrt(l2)) if l2 > 1e-12 else 1.0
                        nw.addData3f(nx * inv_l, -nz * inv_l, ny * inv_l)
                    else:
                        l2 = px * px + py * py + pz * pz
                        inv_l = (1.0 / math.sqrt(l2)) if l2 > 1e-12 else 1.0
                        nw.addData3f(px * inv_l, py * inv_l, pz * inv_l)

                    u_wrap = (0.5 + math.atan2(py, px) / (2.0 * math.pi)) * uv_scale
                    v_wrap = ((pz - min_z) / span_z) * uv_scale
                    if texcoords and idx_v < len(texcoords):
                        u_raw, v_raw = texcoords[idx_v]
                        u_uv = float(u_raw) * uv_scale
                        v_uv = (1.0 - float(v_raw)) * uv_scale
                        if not is_garment:
                            tw.addData2f(u_uv, v_uv)
                        elif abs(u_uv) + abs(v_uv) < 1e-5:
                            tw.addData2f(u_wrap, v_wrap)
                        else:
                            tw.addData2f(0.5 * (u_uv + u_wrap), 0.5 * (v_uv + v_wrap))
                    else:
                        tw.addData2f(u_wrap, v_wrap)

                tris = GeomTriangles(Geom.UH_static)
                n_verts = len(transformed_pts)
                for i0, i1, i2 in tri_indices:
                    if 0 <= i0 < n_verts and 0 <= i1 < n_verts and 0 <= i2 < n_verts:
                        tris.addVertices(i0, i1, i2)
                        tris.closePrimitive()

                if tris.getNumPrimitives() > 0:
                    geom = Geom(vdata)
                    geom.addPrimitive(tris)
                    gnode = GeomNode(f'gnode_{m_idx}_{t_idx}_{p_idx}')
                    gnode.addGeom(geom)
                    part_np = root_np.attachNewNode(gnode)

                    if is_garment:
                        if weave_texture is not None:
                            part_np.setTexture(weave_texture, 1)
                    else:
                        pbr = mat_def.get('pbrMetallicRoughness', {})
                        base_factor = pbr.get('baseColorFactor', [1.0, 1.0, 1.0, 1.0])
                        base_tex_info = pbr.get('baseColorTexture', {})
                        tex_idx = base_tex_info.get('index')
                        orig_tex = None
                        if tex_idx is not None and loader_obj is not None:
                            if tex_idx not in embedded_tex_cache:
                                embedded_tex_cache[tex_idx] = _extract_embedded_texture(
                                    gltf_json, bin_data, tex_idx, loader_obj
                                )
                            orig_tex = embedded_tex_cache[tex_idx]
                        if orig_tex is not None:
                            part_np.setTexture(orig_tex, 1)
                        part_np.setColorScale(
                            float(base_factor[0]),
                            float(base_factor[1]),
                            float(base_factor[2]),
                            float(base_factor[3]) if len(base_factor) > 3 else 1.0
                        )

    return root_np if root_np.getNumChildren() > 0 else None


class MannequinViewer(ShowBase):
    def __init__(self, model_path, texture_path, repeat_factor=6.0, mode_tag='full', turntable=False, light_tag='studio', init_heading=0.0, init_pitch=6.0):
        self._init_showbase_with_fallback()
        self.disableMouse()
        self.repeat_factor = max(1.0, float(repeat_factor or 6.0))
        self.mode_tag = mode_tag or 'full'
        self.turntable = bool(turntable)
        self.light_tag = light_tag or 'studio'
        self.init_heading = float(init_heading or 0.0)
        self.init_pitch = max(-22.0, min(25.0, float(init_pitch or 6.0)))
        self.heading = self.init_heading
        self.pitch = self.init_pitch
        self.distance = 6.6 if self.mode_tag == 'dress' else 7.2
        self.drag = False
        self.last_mouse = None
        self.root = self.render.attachNewNode('garment-studio-root')
        self._lighting()
        self._load_user_model(model_path, texture_path)
        self.accept('mouse1', self._begin_drag)
        self.accept('mouse1-up', self._end_drag)
        self.accept('wheel_up', self._zoom, [-0.5])
        self.accept('wheel_down', self._zoom, [0.5])
        self.accept('arrow_left', self._rotate_step, [-12.0, 0.0])
        self.accept('arrow_right', self._rotate_step, [12.0, 0.0])
        self.accept('arrow_up', self._rotate_step, [0.0, 6.0])
        self.accept('arrow_down', self._rotate_step, [0.0, -6.0])
        self.accept('+', self._zoom, [-0.5])
        self.accept('=', self._zoom, [-0.5])
        self.accept('-', self._zoom, [0.5])
        self.accept('space', self._toggle_turntable)
        self.accept('r', self._reset_view)
        self.accept('escape', self._exit_clean)
        self.taskMgr.add(self._camera_task, 'orbit-camera')
        self._set_camera()

    def _toggle_turntable(self):
        self.turntable = not self.turntable
        log_message('تبديل الدوران التلقائي: ' + ('مفعل' if self.turntable else 'متوقف'))

    def _rotate_step(self, dh, dp):
        self.turntable = False
        self.heading = (self.heading + dh) % 360.0
        self.pitch = max(-22.0, min(22.0, self.pitch + dp))
        self._set_camera()

    def _reset_view(self):
        self.heading = self.init_heading
        self.pitch = self.init_pitch
        self.distance = 6.6 if self.mode_tag == 'dress' else 7.2
        self._set_camera()

    def _exit_clean(self):
        try:
            self.userExit()
        except SystemExit:
            raise
        except Exception:
            os._exit(0)

    def _init_showbase_with_fallback(self):
        attempts = [
            ('pandagl default', [('load-display', 'pandagl')]),
            ('p3tinydisplay software', [('load-display', 'p3tinydisplay')]),
        ]
        last_err = None
        for idx, (label, prc_items) in enumerate(attempts):
            try:
                if idx > 0:
                    loadPrcFileData('', 'window-type none')
                    try:
                        ShowBase.__init__(self)
                        self.destroy()
                    except Exception:
                        pass
                    loadPrcFileData('', 'window-type onscreen')
                for k, v in prc_items:
                    loadPrcFileData('', f'{k} {v}'.strip())
                ShowBase.__init__(self)
                if getattr(self, 'win', None) is not None and not self.win.isClosed():
                    log_message(f'تهيئة نافذة العرض عبر: {label}')
                    return
                last_err = RuntimeError(f'تم إنشاء ShowBase ولكن النافذة مغلقة ({label})')
            except Exception as exc:
                last_err = exc
                log_message(f'فشلت محاولة التهيئة ({label}): {exc}')
        raise RuntimeError(f'تعذر تهيئة نافذة Panda3D بعد عدة محاولات: {last_err}')

    def _lighting(self):
        if self.light_tag == 'bright':
            amb_col = Vec4(0.78, 0.80, 0.86, 1.0)
            key_col = Vec4(1.0, 0.98, 0.92, 1.0)
            bg_col = (0.94, 0.96, 0.99, 1.0)
        elif self.light_tag == 'soft':
            amb_col = Vec4(0.60, 0.63, 0.72, 1.0)
            key_col = Vec4(0.95, 0.91, 0.84, 1.0)
            bg_col = (0.88, 0.91, 0.96, 1.0)
        else:
            amb_col = Vec4(0.68, 0.70, 0.78, 1.0)
            key_col = Vec4(1.0, 0.96, 0.88, 1.0)
            bg_col = (0.91, 0.94, 0.98, 1.0)

        amb = AmbientLight('soft-ambient')
        amb.setColor(amb_col)
        self.render.setLight(self.render.attachNewNode(amb))

        key = DirectionalLight('studio-key')
        key.setColor(key_col)
        key_np = self.render.attachNewNode(key)
        key_np.setHpr(-35, -48, 0)
        self.render.setLight(key_np)

        fill = DirectionalLight('studio-fill')
        fill.setColor(Vec4(0.45, 0.60, 0.85, 1.0))
        fill_np = self.render.attachNewNode(fill)
        fill_np.setHpr(145, -12, 0)
        self.render.setLight(fill_np)

        self.setBackgroundColor(*bg_col)

    def _texture(self, path):
        panda_path = Filename.fromOsSpecific(os.path.abspath(path))
        tex = self.loader.loadTexture(panda_path)
        if tex is None:
            tex = self.loader.loadTexture(path)
        if tex is None:
            raise RuntimeError(f'تعذر تحميل صورة النسيج: {path}')
        tex.setWrapU(Texture.WM_repeat)
        tex.setWrapV(Texture.WM_repeat)
        tex.setMinfilter(SamplerState.FT_linear)
        tex.setMagfilter(SamplerState.FT_linear)
        return tex

    def _load_model_node(self, model_path, weave_texture=None):
        abs_model = os.path.abspath(model_path)
        if abs_model.lower().endswith('.glb'):
            fb = load_glb_fallback_node(
                abs_model,
                repeat_factor=self.repeat_factor,
                weave_texture=weave_texture,
                loader_obj=self.loader
            )
            if fb is not None and not fb.isEmpty():
                log_message(f'تم تحميل المجسم وتلبيس الملبس فقط بنجاح (تكرار={self.repeat_factor})')
                return fb

        if panda3d_gltf is not None:
            try:
                panda_model_path = Filename.fromOsSpecific(abs_model)
                model = self.loader.loadModel(panda_model_path)
                if model is None or model.isEmpty():
                    model = self.loader.loadModel(abs_model)
                if model is not None and not model.isEmpty():
                    model.setTexScale(Texture.getDefault(), self.repeat_factor, self.repeat_factor)
                    if weave_texture is not None:
                        model.setTexture(weave_texture, 1)
                    log_message('تم تحميل المجسم عبر panda3d-gltf')
                    return model
            except Exception as exc:
                log_message('تعذر تحميل panda3d-gltf: ' + str(exc))
        return None

    def _load_user_model(self, model_path, texture_path):
        texture = self._texture(texture_path)
        model = self._load_model_node(model_path, weave_texture=texture)
        if model is None or model.isEmpty():
            raise RuntimeError(
                'تعذر تحميل المجسم. تأكد من سلامة ملف GLB/GLTF.'
            )
        model.reparentTo(self.root)
        model.setName('user-3d-garment-model')
        model.setTwoSided(True)

        try:
            bounds = model.getTightBounds()
            if bounds and bounds[0] is not None and bounds[1] is not None:
                lo, hi = bounds
                center = (lo + hi) * 0.5
                size = hi - lo
                largest = max(abs(size.x), abs(size.y), abs(size.z), 0.001)
                model.setPos(-center.x, -center.y, -center.z)
                scale_mult = 4.9 if self.mode_tag == 'dress' else 4.6
                model.setScale(scale_mult / largest)
                self.distance = 6.6 if self.mode_tag == 'dress' else 7.2
        except Exception as exc:
            log_message('تنبيه عند حساب أبعاد المجسم: ' + str(exc))

    def _begin_drag(self):
        if self.mouseWatcherNode.hasMouse():
            self.turntable = False
            m = self.mouseWatcherNode.getMouse()
            self.last_mouse = (m.x, m.y)
            self.drag = True

    def _end_drag(self):
        self.drag = False
        self.last_mouse = None

    def _zoom(self, amount):
        self.distance = max(4.0, min(15.0, self.distance + amount))

    def _camera_task(self, task):
        if self.drag and self.mouseWatcherNode.hasMouse():
            m = self.mouseWatcherNode.getMouse()
            if self.last_mouse:
                self.heading -= (m.x - self.last_mouse[0]) * 150
                self.pitch = max(-22, min(22, self.pitch + (m.y - self.last_mouse[1]) * 80))
            self.last_mouse = (m.x, m.y)
        elif self.turntable:
            clock = self.clock if hasattr(self, 'clock') else (globalClock if 'globalClock' in globals() else None)
            dt = clock.getDt() if clock is not None else 0.016
            self.heading = (self.heading + 18.0 * max(0.0, min(0.05, dt))) % 360.0
        self._set_camera()
        return Task.cont

    def _set_camera(self):
        h = math.radians(self.heading)
        p = math.radians(self.pitch)
        self.camera.setPos(
            self.distance * math.sin(h),
            -self.distance * math.cos(h),
            self.distance * math.sin(p)
        )
        self.camera.lookAt(0, 0, 0)


if __name__ == '__main__':
    try:
        log_message('\n===== بدء تشغيل عارض المانيكان والمفروشات =====')
        log_message('Python: ' + sys.version.replace('\n', ' '))
        log_message('Executable: ' + sys.executable)
        log_message('Arguments: ' + repr(sys.argv[1:]))

        if len(sys.argv) >= 2 and sys.argv[1].strip():
            chosen_model = sys.argv[1].strip()
        else:
            chosen_model = resolve_default_model()
            log_message('لم يتم تمرير مسار مجسم؛ تم اختيار المجسم الافتراضي: ' + chosen_model)

        if len(sys.argv) >= 3 and sys.argv[2].strip():
            chosen_texture = sys.argv[2].strip()
        else:
            chosen_texture = create_default_weave_texture()
            log_message('لم يتم تمرير صورة نسيج؛ تم توليد خامة افتراضية: ' + chosen_texture)

        repeat_arg = 6.0
        if len(sys.argv) >= 4 and sys.argv[3].strip():
            try:
                repeat_arg = float(sys.argv[3].strip())
            except Exception:
                repeat_arg = 6.0

        mode_arg = 'full'
        if len(sys.argv) >= 5 and sys.argv[4].strip():
            mode_arg = sys.argv[4].strip()

        turntable_arg = True
        if len(sys.argv) >= 6 and sys.argv[5].strip():
            turntable_arg = sys.argv[5].strip().lower() in ('1', 'true', 'yes', 'on')

        light_arg = 'studio'
        if len(sys.argv) >= 7 and sys.argv[6].strip():
            light_arg = sys.argv[6].strip()

        heading_arg = 0.0
        if len(sys.argv) >= 8 and sys.argv[7].strip():
            try:
                heading_arg = float(sys.argv[7].strip())
            except Exception:
                heading_arg = 0.0

        pitch_arg = 6.0
        if len(sys.argv) >= 9 and sys.argv[8].strip():
            try:
                pitch_arg = float(sys.argv[8].strip())
            except Exception:
                pitch_arg = 6.0

        if not chosen_model or not os.path.isfile(chosen_model):
            raise IOError('ملف المجسم غير موجود: ' + str(chosen_model))
        if not chosen_texture or not os.path.isfile(chosen_texture):
            raise IOError('ملف خامة النسيج غير موجود: ' + str(chosen_texture))

        import panda3d.core
        log_message('Panda3D core: loaded')

        app = MannequinViewer(
            chosen_model, chosen_texture,
            repeat_factor=repeat_arg, mode_tag=mode_arg,
            turntable=turntable_arg, light_tag=light_arg,
            init_heading=heading_arg, init_pitch=pitch_arg
        )
        log_message('تم إنشاء نافذة العرض بنجاح؛ بدء حلقة العرض.')
        app.run()
        log_message('انتهت حلقة العرض بصورة طبيعية.')
    except SystemExit:
        log_message('تم إغلاق نافذة العرض بواسطة المستخدم.')
    except BaseException as exc:
        details = traceback.format_exc()
        log_message('فشل تشغيل عارض المانيكان: ' + repr(exc) + '\n' + details)
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(
                'تعذر تشغيل عرض المانيكان',
                'توقف محرك العرض بسبب خطأ. تم حفظ التفاصيل في الملف:\n' + ERROR_LOG +
                '\n\n' + str(exc)
            )
            root.destroy()
        except Exception:
            pass
        os._exit(1)
