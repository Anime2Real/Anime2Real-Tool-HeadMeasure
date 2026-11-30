import SceneKit
import SwiftUI
import UIKit

/// Interactive SceneKit preview of the mesh used for measurement.
struct MeshPreviewView: UIViewRepresentable {
    let mesh: Mesh

    func makeCoordinator() -> Coordinator {
        Coordinator()
    }

    func makeUIView(context: Context) -> SCNView {
        let view = SCNView()
        view.backgroundColor = .clear
        view.allowsCameraControl = true
        view.autoenablesDefaultLighting = false
        view.antialiasingMode = .multisampling4X
        view.isPlaying = false
        view.defaultCameraController.interactionMode = .orbitTurntable
        view.defaultCameraController.inertiaEnabled = true

        context.coordinator.mesh = mesh
        context.coordinator.rebuild(in: view, mesh: mesh)
        return view
    }

    func updateUIView(_ uiView: SCNView, context: Context) {
        guard context.coordinator.mesh != mesh else { return }
        context.coordinator.mesh = mesh
        context.coordinator.rebuild(in: uiView, mesh: mesh)
    }

    static func dismantleUIView(_ uiView: SCNView, coordinator: Coordinator) {
        uiView.scene = nil
    }

    @MainActor
    final class Coordinator {
        var mesh: Mesh?

        func rebuild(in view: SCNView, mesh: Mesh) {
            let scene = SCNScene()
            let bounds = MeshPreviewBounds(mesh: mesh)
            let root = SCNNode()
            // Center the mesh at the scene origin so SceneKit's orbit camera
            // rotates around the head rather than the file's arbitrary origin.
            root.position = SCNVector3(
                -bounds.center.x,
                -bounds.center.y,
                -bounds.center.z
            )
            scene.rootNode.addChildNode(root)

            let meshNode = SCNNode(geometry: Self.makeGeometry(mesh))
            meshNode.geometry?.materials = [Self.makeMeshMaterial()]
            root.addChildNode(meshNode)

            Self.addLights(to: scene)
            let cameraNode = Self.makeCamera(radius: bounds.radius)
            scene.rootNode.addChildNode(cameraNode)
            view.scene = scene
            view.pointOfView = cameraNode
            view.defaultCameraController.target = SCNVector3(0, 0, 0)
        }

        private static func makeMeshMaterial() -> SCNMaterial {
            let material = SCNMaterial()
            material.diffuse.contents = UIColor(red: 0.28, green: 0.66, blue: 0.86, alpha: 1.0)
            material.specular.contents = UIColor.white.withAlphaComponent(0.35)
            material.shininess = 0.30
            material.lightingModel = .blinn
            material.isDoubleSided = true
            return material
        }

        private static func makeGeometry(_ mesh: Mesh) -> SCNGeometry {
            let vertices = mesh.vertices.map(scn)
            let indices = mesh.triangleIndices.map { UInt32($0) }
            let vertexSource = SCNGeometrySource(vertices: vertices)
            let normalSource = SCNGeometrySource(normals: computeNormals(mesh))
            let element = SCNGeometryElement(
                indices: indices,
                primitiveType: .triangles
            )
            return SCNGeometry(sources: [vertexSource, normalSource], elements: [element])
        }

        private static func computeNormals(_ mesh: Mesh) -> [SCNVector3] {
            var normals = [Vector3](
                repeating: .zero,
                count: mesh.vertices.count
            )
            var index = 0
            while index < mesh.triangleIndices.count {
                let aIndex = mesh.triangleIndices[index]
                let bIndex = mesh.triangleIndices[index + 1]
                let cIndex = mesh.triangleIndices[index + 2]
                let a = mesh.vertices[aIndex]
                let b = mesh.vertices[bIndex]
                let c = mesh.vertices[cIndex]
                let normal = (b - a).cross(c - a)
                normals[aIndex] = normals[aIndex] + normal
                normals[bIndex] = normals[bIndex] + normal
                normals[cIndex] = normals[cIndex] + normal
                index += 3
            }
            return normals.map {
                scn($0.normalized(fallback: Vector3(x: 0, y: 1, z: 0)))
            }
        }

        private static func addLights(to scene: SCNScene) {
            let ambient = SCNLight()
            ambient.type = .ambient
            ambient.intensity = 650
            ambient.color = UIColor.white
            let ambientNode = SCNNode()
            ambientNode.light = ambient
            scene.rootNode.addChildNode(ambientNode)

            let key = SCNLight()
            key.type = .directional
            key.intensity = 900
            key.color = UIColor.white
            let keyNode = SCNNode()
            keyNode.light = key
            keyNode.eulerAngles = SCNVector3(-0.65, 0.75, 0)
            scene.rootNode.addChildNode(keyNode)

            let fill = SCNLight()
            fill.type = .directional
            fill.intensity = 350
            fill.color = UIColor.white.withAlphaComponent(0.8)
            let fillNode = SCNNode()
            fillNode.light = fill
            fillNode.eulerAngles = SCNVector3(0.45, -0.85, 0)
            scene.rootNode.addChildNode(fillNode)
        }

        private static func makeCamera(radius: Double) -> SCNNode {
            let camera = SCNCamera()
            camera.fieldOfView = 38
            camera.zNear = max(radius * 0.01, 0.01)
            camera.zFar = max(radius * 20, 100)

            let distance = radius / tan((38.0 * .pi / 180.0) / 2.0) * 1.35
            let node = SCNNode()
            node.camera = camera
            node.position = SCNVector3(0, 0, Float(distance))
            return node
        }

        private static func scn(_ point: Vector3) -> SCNVector3 {
            SCNVector3(Float(point.x), Float(point.y), Float(point.z))
        }

    }
}

private struct MeshPreviewBounds {
    let minimum: Vector3
    let maximum: Vector3

    init(mesh: Mesh) {
        guard var minimum = mesh.vertices.first else {
            self.minimum = .zero
            self.maximum = .zero
            return
        }
        var maximum = minimum
        for vertex in mesh.vertices {
            minimum.x = min(minimum.x, vertex.x)
            minimum.y = min(minimum.y, vertex.y)
            minimum.z = min(minimum.z, vertex.z)
            maximum.x = max(maximum.x, vertex.x)
            maximum.y = max(maximum.y, vertex.y)
            maximum.z = max(maximum.z, vertex.z)
        }
        self.minimum = minimum
        self.maximum = maximum
    }

    var center: Vector3 {
        (minimum + maximum) * 0.5
    }

    var extents: Vector3 {
        maximum - minimum
    }

    var radius: Double {
        max(max(extents.x, extents.y, extents.z) / 2, 0.001)
    }
}

struct MeshPreviewCard: View {
    let mesh: Mesh?
    let landmarks: Landmarks?

    @State private var isExpanded = false

    var body: some View {
        SectionCard(title: "3D 网格预览", systemImage: "cube.transparent") {
            if let mesh {
                ZStack(alignment: .topLeading) {
                    LinearGradient(
                        colors: [
                            Color(uiColor: .secondarySystemBackground),
                            Color(uiColor: .tertiarySystemFill).opacity(0.55)
                        ],
                        startPoint: .topLeading,
                        endPoint: .bottomTrailing
                    )

                    MeshPreviewView(mesh: mesh)
                        .padding(4)

                    Label("单指旋转 · 双指缩放", systemImage: "hand.draw")
                        .font(.caption2)
                        .padding(.horizontal, 8)
                        .padding(.vertical, 6)
                        .background(.ultraThinMaterial, in: Capsule())
                        .padding(10)

                    VStack {
                        HStack {
                            Spacer()
                            Button {
                                isExpanded = true
                            } label: {
                                Image(systemName: "arrow.up.left.and.arrow.down.right")
                                    .font(.caption.weight(.semibold))
                                    .padding(8)
                                    .background(.ultraThinMaterial, in: Circle())
                            }
                            .buttonStyle(.plain)
                            .accessibilityLabel("全屏查看 3D 网格")
                        }
                        Spacer(minLength: 0)
                    }
                    .padding(10)
                }
                .frame(height: 320)
                .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 14, style: .continuous)
                        .strokeBorder(Color.primary.opacity(0.08), lineWidth: 1)
                )

                HStack(spacing: 6) {
                    Label("landmarks", systemImage: "mappin.and.ellipse")
                    Spacer(minLength: 0)
                    Text("\(landmarkCount) 点")
                }
                .font(.caption2)
                .foregroundStyle(.secondary)

                Text("当前预览显示最终网格；拖动旋转、双指缩放。landmarks 数值见报告。坐标：X 左 · Y 上 · Z 前。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            } else {
                HStack(spacing: 12) {
                    Image(systemName: "cube.transparent")
                        .font(.system(size: 34, weight: .light))
                        .foregroundStyle(.secondary)
                    VStack(alignment: .leading, spacing: 3) {
                        Text("选择 OBJ 后显示 3D 预览")
                            .font(.subheadline.weight(.medium))
                        Text("可旋转、缩放查看网格；landmarks 数值见报告。")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }
                .frame(maxWidth: .infinity, minHeight: 140, alignment: .leading)
            }
        }
        .sheet(isPresented: $isExpanded) {
            NavigationStack {
                Group {
                    if let mesh {
                        ZStack {
                            Color(uiColor: .systemBackground)
                                .ignoresSafeArea()
                            MeshPreviewView(mesh: mesh)
                        }
                    } else {
                        ContentUnavailableView(
                            "没有可预览的网格",
                            systemImage: "cube.transparent"
                        )
                    }
                }
                .navigationTitle("3D 网格预览")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("完成") {
                            isExpanded = false
                        }
                    }
                }
            }
        }
    }

    private var landmarkCount: Int {
        guard let landmarks else { return 0 }
        var count = 8
        if landmarks.leftEuryon != nil { count += 1 }
        if landmarks.rightEuryon != nil { count += 1 }
        return count
    }


}
