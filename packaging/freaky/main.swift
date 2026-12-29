// Freaky's link to Apple's on-device model (Foundation Models, macOS 26, Apple Intelligence).
// CrateFreak runs it only for commands its own rules do not understand.
//   freaky --check          prints "ok", or why the model cannot be used (in Italian)
//   freaky < request.json   {"text": "...", "fields": [{"key", "label", "words"}]}
//                           prints {"actions": [{"op", "field", "value"}], "allTracks": bool}
// Build: swiftc -parse-as-library -O -target arm64-apple-macos26 main.swift -o freaky
import Foundation
import FoundationModels

struct Field: Decodable { let key: String; let label: String; let words: [String] }
struct Request: Decodable { let text: String; let fields: [Field] }

func status() -> String {
    switch SystemLanguageModel.default.availability {
    case .available: return "ok"
    case .unavailable(.deviceNotEligible): return "questo Mac non supporta Apple Intelligence"
    case .unavailable(.appleIntelligenceNotEnabled): return "attiva Apple Intelligence nelle Impostazioni di Sistema"
    case .unavailable(.modelNotReady): return "il modello Apple non è ancora pronto (download in corso)"
    default: return "modello Apple non disponibile"
    }
}

@main struct Freaky {
    static func main() async {
        if CommandLine.arguments.contains("--check") {
            print(status())
            return
        }
        guard status() == "ok" else {
            FileHandle.standardError.write(Data(status().utf8)); exit(2)
        }
        do {
            let input = FileHandle.standardInput.readDataToEndOfFile()
            let req = try JSONDecoder().decode(Request.self, from: input)
            let action = DynamicGenerationSchema(name: "Action", properties: [
                .init(name: "op", description: "clear = svuota il campo, set = scrivi value nel campo",
                      schema: DynamicGenerationSchema(name: "Op", anyOf: ["clear", "set"])),
                .init(name: "field", schema: DynamicGenerationSchema(name: "Field", anyOf: req.fields.map(\.key))),
                .init(name: "value", description: "il valore da scrivere; vuoto per clear",
                      schema: DynamicGenerationSchema(type: String.self)),
            ])
            let command = DynamicGenerationSchema(name: "Command", properties: [
                .init(name: "actions", schema: DynamicGenerationSchema(arrayOf: DynamicGenerationSchema(referenceTo: "Action"))),
                .init(name: "allTracks", description: "true solo se l'utente dice tutte le tracce o tutti i brani",
                      schema: DynamicGenerationSchema(type: Bool.self)),
            ])
            let schema = try GenerationSchema(root: command, dependencies: [action])
            let names = req.fields.map { "\($0.key): \($0.label) (\($0.words.joined(separator: ", ")))" }.joined(separator: "\n")
            let session = LanguageModelSession(instructions: """
                Sei Freaky, l'assistente di CrateFreak, un'app per sistemare i tag dei brani musicali.
                Traduci il comando dell'utente in azioni sui campi dei tag. Usa solo questi campi:
                \(names)
                Non inventare valori: per set usa esattamente il valore scritto dall'utente.
                """)
            let r = try await session.respond(to: req.text, schema: schema)
            print(r.content.jsonString)
        } catch {
            FileHandle.standardError.write(Data("\(error)".utf8)); exit(1)
        }
    }
}
