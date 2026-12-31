import SwiftUI
import LeonardoSync
import LeonardoSyncUI

struct DesktopDownloadBrowser: View {
    let controller: DesktopPeerController
    private var library: DownloadLibrary { controller.downloads }
    let projectID: UUID
    let showNonDocumentFiles: Bool
    let sourceName: String?
    let initialPath: String?
    @State private var selected: RemoteFileEntry?
    @Environment(\.dismiss) private var dismiss
    private var spanish: Bool { LanguageSettings.shared.language == .spanish }

    init(controller: DesktopPeerController, projectID: UUID, initialPath: String? = nil, showNonDocumentFiles: Bool, sourceName: String? = nil) {
        self.controller = controller
        self.projectID = projectID
        self.showNonDocumentFiles = showNonDocumentFiles
        self.sourceName = sourceName
        self.initialPath = initialPath
        _selected = State(initialValue: initialPath.flatMap { path in
            guard let project = controller.downloads.projects.first(where: { $0.id == projectID }),
                  project.effectivePolicy(path) != .excluded else { return nil }
            return project.catalogue.files.first(where: { $0.path == path })
        })
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            header
            if selected == nil { SyncTransferProgressView(spanish: spanish) }
            NavigationStack {
                Group {
                    if let project = library.projects.first(where: { $0.id == projectID }) {
                        DesktopLocalSyncInspector(project: project, controller: controller,
                                                  showNonDocumentFiles: showNonDocumentFiles, initialPath: initialPath,
                                                  open: { selected = $0 }, close: { dismiss() })
                    } else {
                        Text(L10n.text("Project unavailable"))
                    }
                }
                    .navigationDestination(item: $selected) { entry in
                        RemoteDocumentPreview(library: library, projectID: projectID, entry: entry, spanish: spanish)
                    }
            }
        }
        .padding(24)
        .frame(width: 780, height: 490)
    }

    private var header: some View {
        HStack {
            if let project = library.projects.first(where: { $0.id == projectID }) {
                ProjectIdentityLabel(name: project.descriptor.name, identity: .received, detail: sourceName)
                    .font(.title2.bold())
                    .accessibilityAddTraits(.isHeader)
            }
            Spacer()
            if selected != nil || !library.projects.contains(where: { $0.id == projectID }) {
                Button(L10n.text("Done")) { dismiss() }
                    .buttonStyle(PremiumButtonStyle())
                    .keyboardShortcut(.cancelAction)
            }
        }
    }
}
