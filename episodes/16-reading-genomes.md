## Eight hours

A three-month-old baby was brought to the emergency department at Stanford, in California, with seizures that nobody could explain. It was clearly a form of epilepsy, but epilepsy has many causes, and the right treatment depends on which one it is. The baby was enrolled in a study led by Euan Ashley, which was testing how fast a whole human genome could be sequenced and interpreted. In just over eight hours the team had a diagnosis: a mutation in a single gene that accounted for the seizures. Standard testing, Ashley said, would have left them without an answer for many weeks. Of the twelve seriously ill patients in that study, published in 2022, five got a genetic diagnosis, and their fastest sequencing run took five hours and two minutes, quicker than anyone had managed before.

The first human genome took thirteen years, from 1990 to 2003, and a few billion dollars. What changed?

There is no microscope that lets you look along a strand and read off the bases. Every method works indirectly, and most depend on a fact from episode three. DNA polymerase adds a base only if it pairs correctly with the template strand. Watch which base it adds, and you know the template's sequence.

## One piece at a time

First you usually need more DNA. The polymerase chain reaction, or PCR, makes it. Add to the sample a polymerase, the four bases, and two primers, short pieces of nucleic acid chosen to pair on either side of the region you want. Heat pulls the two strands apart. Cool, and the primers stick. Warm, and the polymerase copies across the region between them. Each cycle doubles the copies, so thirty cycles give about a billion. A polymerase from a hot-spring bacterium survives the heating, so the whole process takes an hour or two. PCR is why a forensic laboratory can work from a trace and a clinic can test for a virus.

Frederick Sanger's method, from the 1970s, gives several hundred bases at a time. Copy many strands at once, with a small amount of modified bases mixed in. When the polymerase adds a modified base, that strand stops growing. Across millions of copies, strands stop at every position. Each of the four modified bases carries a different fluorescent dye. Sort the strands by length, and the order of colours is the sequence.

The Human Genome Project used this method. Its draft of 2001 and improved version of 2003 were composites from several donors, with gaps in long stretches of repetitive DNA, where every copy looks like every other. The first truly gapless human genome came only in 2022.

## Millions of pieces at once

What made genomes cheap was doing millions of fragments in parallel, which is called massively parallel or short-read sequencing. Break the genome into pieces a few hundred bases long and fix them to a flat surface, each copied in place into its own spot. Then add labelled bases that are blocked, so each strand can take only one. Photograph the surface, note each spot's colour, remove the label and the block, and repeat. Hundreds of millions of spots each yield a read a few hundred bases long. The chemistry is still a polymerase reporting on a template. What changed is that one image holds hundreds of millions of answers, and a single run of a modern instrument produces enough sequence for dozens of human genomes. The cost of a genome fell to about a thousand dollars by the mid-2010s. As of 2026 some manufacturers advertise a few hundred dollars or less, figures that leave out the analysis and the clinical interpretation.

Short reads have a weakness: one that lands inside a long repeat cannot be placed. Long-read sequencing, with reads of tens of thousands of bases, solves this. One kind watches a single polymerase copying a single molecule. Another pulls a strand of DNA through a tiny protein pore while measuring the electrical current, which changes with the bases inside the pore. Long reads closed the gaps in 2022, and the Stanford team used the pore method.

## From reads to meaning

Software matches every short read to its place in the reference genome, an agreed high-quality human sequence, and then lists the positions where the person differs. That is variant calling. Two unrelated people differ at about one base in a thousand, so the list runs to millions of variants, nearly all harmless. Finding the one that matters is the hard part. A single reference also represents some populations better than others, so a pangenome is being built from many complete genomes, with a release covering a few hundred people in 2025.

You can choose how much to sequence. The exome, just the protein-coding exons, is about one to one and a half percent of the genome. It is cheaper and easier to interpret, but it misses a cause sitting in an enhancer. Whole-genome sequencing covers everything, coding and noncoding alike.

The same machines handle RNA once reverse transcription has turned it into DNA. RNA sequencing counts each messenger RNA, showing which genes are on and how strongly. Done cell by cell, single-cell sequencing shows a tissue as a mixture of distinct cell states. Three related methods return in Part five. Bisulfite sequencing shows which cytosines carry a methyl group. ChIP-seq shows where a chosen protein or histone mark sits on the DNA. ATAC-seq shows which stretches of DNA are open.

Four uses are now routine. Sequencing a child with an unexplained illness, often alongside both parents, finds the cause in around a third of cases. Sequencing a tumour finds the mutations driving it and sometimes points to a drug that targets one of them. In pregnancy, fragments of placental DNA in the mother's blood can be screened for conditions such as trisomy twenty-one, and a positive result needs confirming. And most consumer tests check only a selected set of single nucleotide polymorphisms, or SNPs, the common single-base variants from episode ten, so they can miss a rare disease-causing change entirely.

## Recap

Sequencing works by watching a polymerase copy a template. PCR multiplies one region, Sanger sequencing handles one piece at a time, and short-read machines handle hundreds of millions at once, which cut the cost of a genome from billions of dollars to hundreds. Long reads span repeats, and software turns reads into a list of variants against a reference, now joined by a pangenome. The same instruments measure RNA, single cells and epigenetic marks. Once a genome can be sequenced cheaply, can it also be changed?
